from __future__ import annotations

import io
import base64
import pathlib
from typing import Any, Union, Mapping, TypeVar, cast
from datetime import date, datetime
from collections.abc import Iterable, Iterator
from typing_extensions import Literal, Required, NotRequired, get_args, override, get_type_hints as _get_type_hints

import anyio
import pydantic

from ._utils import (
    is_list,
    is_given,
    lru_cache,
    is_mapping,
    is_iterable,
    is_sequence,
)
from .._files import is_base64_file_input
from .._types import RequestOptions
from ._compat import get_origin, is_typeddict
from ._typing import (
    is_list_type,
    is_union_type,
    is_iterable_type,
    is_required_type,
    is_sequence_type,
    is_annotated_type,
    is_not_required_type,
    strip_annotated_type,
)

_T = TypeVar("_T")


# TODO: support for drilling globals() and locals()
# TODO: ensure works correctly with forward references in all cases


PropertyFormat = Literal["iso8601", "base64", "custom"]

# Use the SDK's native annotation classes so custom types keep the full dispatch.
_REQUIRED_TYPE = type(Required[str])
_UNION_TYPE = type(Union[str, int])
_LITERAL_TYPE = type(PropertyFormat)
_TYPED_DICT_META = type(RequestOptions)


class PropertyInfo:
    """Metadata class to be used in Annotated types to provide information about a given type.

    For example:

    class MyParams(TypedDict):
        account_holder_name: Annotated[str, PropertyInfo(alias='accountHolderName')]

    This means that {'account_holder_name': 'Robert'} will be transformed to {'accountHolderName': 'Robert'} before being sent to the API.
    """

    alias: str | None
    format: PropertyFormat | None
    format_template: str | None
    discriminator: str | None

    def __init__(
        self,
        *,
        alias: str | None = None,
        format: PropertyFormat | None = None,
        format_template: str | None = None,
        discriminator: str | None = None,
    ) -> None:
        self.alias = alias
        self.format = format
        self.format_template = format_template
        self.discriminator = discriminator

    @override
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(alias='{self.alias}', format={self.format}, format_template='{self.format_template}', discriminator='{self.discriminator}')"


def maybe_transform(
    data: object,
    expected_type: object,
) -> Any | None:
    """Wrapper over `transform()` that allows `None` to be passed.

    See `transform()` for more details.
    """
    if data is None:
        return None
    return transform(data, expected_type)


# Wrapper over _transform_recursive providing fake types
def transform(
    data: _T,
    expected_type: object,
) -> _T:
    """Transform dictionaries based off of type information from the given type, for example:

    ```py
    class Params(TypedDict, total=False):
        card_id: Required[Annotated[str, PropertyInfo(alias="cardID")]]


    transformed = transform({"card_id": "<my card ID>"}, Params)
    # {'cardID': '<my card ID>'}
    ```

    Any keys / data that does not have type information given will be included as is.

    It should be noted that the transformations that this function does are not represented in the type system.
    """
    transformed = _transform_recursive(data, annotation=cast(type, expected_type))
    return cast(_T, transformed)


@lru_cache(maxsize=8096)
def _get_annotated_type(type_: type) -> type | None:
    """If the given type is an `Annotated` type then it is returned, if not `None` is returned.

    This also unwraps the type when applicable, e.g. `Required[Annotated[T, ...]]`
    """
    if is_required_type(type_) or is_not_required_type(type_):
        # Unwrap Required or NotRequired to expose the Annotated metadata
        type_ = get_args(type_)[0]

    if is_annotated_type(type_):
        return type_

    return None


def _maybe_transform_key(key: str, type_: type) -> str:
    """Transform the given `data` based on the annotations provided in `type_`.

    Note: this function only looks at `Annotated` types that contain `PropertyInfo` metadata.
    """
    annotated_type = _get_annotated_type(type_)
    if annotated_type is None:
        # no `Annotated` definition for this type, no transformation needed
        return key

    # ignore the first argument as it is the actual type
    annotations = get_args(annotated_type)[1:]
    for annotation in annotations:
        if isinstance(annotation, PropertyInfo) and annotation.alias is not None:
            return annotation.alias

    return key


def _no_transform_needed(annotation: type) -> bool:
    return annotation == float or annotation == int


def _transform_recursive(
    data: object,
    *,
    annotation: type,
    inner_type: type | None = None,
) -> object:
    """Transform the given data against the expected type.

    Args:
        annotation: The direct type annotation given to the particular piece of data.
            This may or may not be wrapped in metadata types, e.g. `Required[T]`, `Annotated[T, ...]` etc

        inner_type: If applicable, this is the "inside" type. This is useful in certain cases where the outside type
            is a container type such as `List[T]`. In that case `inner_type` should be set to `T` so that each entry in
            the list can be transformed using the metadata from the container type.

            Defaults to the same value as the `annotation` argument.
    """
    if inner_type is None:
        inner_type = annotation

    stripped_type = strip_annotated_type(inner_type)
    origin = get_origin(stripped_type) or stripped_type
    if is_typeddict(stripped_type) and is_mapping(data):
        return _transform_typeddict(data, stripped_type)

    if origin == dict and is_mapping(data):
        args = get_args(stripped_type)
        items_type = args[1] if len(args) > 1 else object
        return {key: _transform_recursive(value, annotation=items_type) for key, value in data.items()}

    if (
        # List[T]
        (is_list_type(stripped_type) and is_list(data))
        # Iterable[T]
        or (is_iterable_type(stripped_type) and is_iterable(data) and not isinstance(data, str))
        # Sequence[T]
        or (is_sequence_type(stripped_type) and is_sequence(data) and not isinstance(data, str))
    ):
        # dicts are technically iterable, but it is an iterable on the keys of the dict and is not usually
        # intended as an iterable, so we don't transform it.
        if isinstance(data, dict):
            return cast(object, data)

        args = get_args(stripped_type)
        inner_type = cast(type, args[0]) if args else object
        if _no_transform_needed(inner_type):
            # for some types there is no need to transform anything, so we can get a small
            # perf boost from skipping that work.

            # but we still need to convert to a list to ensure the data is json-serializable
            if is_list(data):
                return data
            return list(data)

        if type(data) is list and len(data) >= 8 and type(inner_type) is _UNION_TYPE:
            return [
                row if plain else _transform_recursive(row, annotation=annotation, inner_type=inner_type)
                for row, plain in _text_rows(data, inner_type)
            ]
        return [_transform_recursive(d, annotation=annotation, inner_type=inner_type) for d in data]

    if is_union_type(stripped_type):
        # For union types we run the transformation against all subtypes to ensure that everything is transformed.

        # TODO: there may be edge cases where the same normalized field name will transform to two different names
        # in different subtypes.
        for subtype in get_args(stripped_type):
            if type(data) is dict and type(subtype) is _TYPED_DICT_META:
                data = _transform_typeddict(cast("Mapping[str, object]", data), subtype)
            else:
                data = _transform_recursive(data, annotation=annotation, inner_type=subtype)
        return data

    if isinstance(data, pydantic.BaseModel):
        from .._compat import model_dump

        return model_dump(data, exclude_unset=True, mode="json", exclude=getattr(data, "__api_exclude__", None))

    annotated_type = _get_annotated_type(annotation)
    if annotated_type is None:
        return data

    # ignore the first argument as it is the actual type
    annotations = get_args(annotated_type)[1:]
    for annotation in annotations:
        if isinstance(annotation, PropertyInfo) and annotation.format is not None:
            return _format_data(data, annotation.format, annotation.format_template)

    return data


def _format_data(data: object, format_: PropertyFormat, format_template: str | None) -> object:
    if isinstance(data, (date, datetime)):
        if format_ == "iso8601":
            return data.isoformat()

        if format_ == "custom" and format_template is not None:
            return data.strftime(format_template)

    if format_ == "base64" and is_base64_file_input(data):
        binary: str | bytes | None = None

        if isinstance(data, pathlib.Path):
            binary = data.read_bytes()
        elif isinstance(data, io.IOBase):
            binary = data.read()

            if isinstance(binary, str):
                binary = binary.encode()

        if not isinstance(binary, bytes):
            raise RuntimeError(f"Could not read bytes from {data}; Received {type(binary)}")

        return base64.b64encode(binary).decode("ascii")

    return data


def _plain_text_field(field: Any) -> bool:
    """Recognize strings and string literals with no field alias or format."""
    if type(field) is _REQUIRED_TYPE and (field.__origin__ is Required or field.__origin__ is NotRequired):
        args = field.__args__
        if type(args) is not tuple or len(args) != 1:
            return False
        field = args[0]
    if field is str:
        return True
    if type(field) is _UNION_TYPE:
        choices = field.__args__
        if type(choices) is not tuple or not choices or get_origin(field) is not Union:
            return False
    else:
        choices = (field,)
    for item in choices:
        if item is str or item is type(None):
            continue
        if type(item) is not _LITERAL_TYPE or item.__origin__ is not Literal:
            return False
        values = item.__args__
        if type(values) is not tuple or not values:
            return False
        for value in values:
            if type(value) is not str:
                return False
    return True


def _text_row_field(field: Any, *, nested: bool = False) -> bool:
    """Recognize plain alternatives, including a single list of content parts."""
    if type(field) is _REQUIRED_TYPE and (field.__origin__ is Required or field.__origin__ is NotRequired):
        args = field.__args__
        if type(args) is not tuple or len(args) != 1:
            return False
        field = args[0]
    if type(field) is _UNION_TYPE:
        choices = field.__args__
        if type(choices) is not tuple or not choices or get_origin(field) is not Union:
            return False
    else:
        choices = (field,)
    for item in choices:
        if item is str or item is type(None) or item is object:
            continue
        if type(item) is _LITERAL_TYPE and _plain_text_field(item):
            continue
        if type(item) is _TYPED_DICT_META and type(item).__hash__ is type.__hash__ and type(item).__eq__ is type.__eq__:
            continue
        if nested or type(item) is not _REQUIRED_TYPE:
            return False
        origin = get_origin(item)
        if origin is not list and origin is not Iterable:
            return False
        args = get_args(item)
        if type(args) is not tuple or len(args) != 1 or not _text_row_field(args[0], nested=True):
            return False
    return True


def _text_row_hints(alternatives: tuple[Any, ...]) -> list[dict[str, Any]] | None:
    """Collect live annotation dictionaries once for an uninterrupted run of text values."""
    if is_mapping(""):
        return None
    annotations = []
    for item in alternatives:
        if type(item) is not _TYPED_DICT_META or not _text_row_field(item):
            return None
        hints = get_type_hints(item, include_extras=True)
        if type(hints) is not dict or any(type(k) is not str for k in hints):
            return None
        annotations.append(hints)
    return annotations


def _text_rows(rows: list[Any], union: type) -> Iterator[tuple[Any, bool]]:
    """Reuse plain field checks only within one consecutive run of text rows."""
    items = iter(rows)
    alternatives = get_args(union)
    hints: list[dict[str, Any]] | None = None
    keys: set[str] | None = None
    inspected_fields = 0
    for row in items:
        if (
            type(alternatives) is not tuple
            or get_args(union) is not alternatives
            or get_type_hints is not _cached_hints
        ):
            yield row, False
            break
        # Check the copy that will be returned, even if the caller edits the original.
        snapshot: dict[Any, Any] | None = row.copy() if type(row) is dict else None
        if snapshot is None or not all(type(k) is str and type(v) is str for k, v in snapshot.items()):
            # Nested values and custom mappings can change the annotations for later rows.
            hints = None
            keys = None
            yield row, False
            # Avoid scanning wide schemas repeatedly across short text runs.
            if inspected_fields >= len(rows) * len(alternatives):
                break
            continue
        if keys is not None:
            # Wait for a second text row before inspecting the union.
            if hints is None:
                hints = _text_row_hints(alternatives)
                if hints is None:
                    yield row, False
                    break
                inspected_fields += sum(map(len, hints))
            if not keys.issuperset(snapshot):
                extra = snapshot.keys() - keys
                if any(not _text_row_field(fields[key]) for fields in hints for key in extra if key in fields):
                    hints = None
                    yield row, False
                    break
                keys.update(extra)
            yield snapshot, True
            continue

        # Evaluating a forward reference can run user code. Wait until the
        # ordinary conversion of an entire row uses only cached annotations.
        before = _hint_cache_info()
        yield row, False
        if get_args(union) is not alternatives or get_type_hints is not _cached_hints:
            break
        after = _hint_cache_info()
        if (
            before.misses != after.misses
            or before.currsize != after.currsize
            or after.hits - before.hits != len(alternatives)
        ):
            continue
        keys = set()
    for row in items:
        yield row, False


def _transform_typeddict(
    data: Mapping[str, object],
    expected_type: type,
) -> Mapping[str, object]:
    result: dict[str, object] = {}
    annotations = get_type_hints(expected_type, include_extras=True)
    for key, value in data.items():
        if not is_given(value):
            # we don't need to include omitted values here as they'll
            # be stripped out before the request is sent anyway
            continue

        type_ = annotations.get(key)
        if type_ is None:
            # we do not have a type annotation for this field, leave it as is
            result[key] = value
        elif type(value) is str and (type_ is str or _plain_text_field(type_)):
            result[key] = value
        else:
            result[_maybe_transform_key(key, type_)] = _transform_recursive(value, annotation=type_)
    return result


async def async_maybe_transform(
    data: object,
    expected_type: object,
) -> Any | None:
    """Wrapper over `async_transform()` that allows `None` to be passed.

    See `async_transform()` for more details.
    """
    if data is None:
        return None
    return await async_transform(data, expected_type)


async def async_transform(
    data: _T,
    expected_type: object,
) -> _T:
    """Transform dictionaries based off of type information from the given type, for example:

    ```py
    class Params(TypedDict, total=False):
        card_id: Required[Annotated[str, PropertyInfo(alias="cardID")]]


    transformed = transform({"card_id": "<my card ID>"}, Params)
    # {'cardID': '<my card ID>'}
    ```

    Any keys / data that does not have type information given will be included as is.

    It should be noted that the transformations that this function does are not represented in the type system.
    """
    transformed = await _async_transform_recursive(data, annotation=cast(type, expected_type))
    return cast(_T, transformed)


async def _async_transform_recursive(
    data: object,
    *,
    annotation: type,
    inner_type: type | None = None,
) -> object:
    """Transform the given data against the expected type.

    Args:
        annotation: The direct type annotation given to the particular piece of data.
            This may or may not be wrapped in metadata types, e.g. `Required[T]`, `Annotated[T, ...]` etc

        inner_type: If applicable, this is the "inside" type. This is useful in certain cases where the outside type
            is a container type such as `List[T]`. In that case `inner_type` should be set to `T` so that each entry in
            the list can be transformed using the metadata from the container type.

            Defaults to the same value as the `annotation` argument.
    """
    if inner_type is None:
        inner_type = annotation

    stripped_type = strip_annotated_type(inner_type)
    origin = get_origin(stripped_type) or stripped_type
    if is_typeddict(stripped_type) and is_mapping(data):
        return await _async_transform_typeddict(data, stripped_type)

    if origin == dict and is_mapping(data):
        args = get_args(stripped_type)
        items_type = args[1] if len(args) > 1 else object
        return {key: _transform_recursive(value, annotation=items_type) for key, value in data.items()}

    if (
        # List[T]
        (is_list_type(stripped_type) and is_list(data))
        # Iterable[T]
        or (is_iterable_type(stripped_type) and is_iterable(data) and not isinstance(data, str))
        # Sequence[T]
        or (is_sequence_type(stripped_type) and is_sequence(data) and not isinstance(data, str))
    ):
        # dicts are technically iterable, but it is an iterable on the keys of the dict and is not usually
        # intended as an iterable, so we don't transform it.
        if isinstance(data, dict):
            return cast(object, data)

        args = get_args(stripped_type)
        inner_type = cast(type, args[0]) if args else object
        if _no_transform_needed(inner_type):
            # for some types there is no need to transform anything, so we can get a small
            # perf boost from skipping that work.

            # but we still need to convert to a list to ensure the data is json-serializable
            if is_list(data):
                return data
            return list(data)

        if type(data) is list and len(data) >= 8 and type(inner_type) is _UNION_TYPE:
            return [
                row if plain else await _async_transform_recursive(row, annotation=annotation, inner_type=inner_type)
                for row, plain in _text_rows(data, inner_type)
            ]
        return [await _async_transform_recursive(d, annotation=annotation, inner_type=inner_type) for d in data]

    if is_union_type(stripped_type):
        # For union types we run the transformation against all subtypes to ensure that everything is transformed.

        # TODO: there may be edge cases where the same normalized field name will transform to two different names
        # in different subtypes.
        for subtype in get_args(stripped_type):
            if type(data) is dict and type(subtype) is _TYPED_DICT_META:
                data = await _async_transform_typeddict(cast("Mapping[str, object]", data), subtype)
            else:
                data = await _async_transform_recursive(data, annotation=annotation, inner_type=subtype)
        return data

    if isinstance(data, pydantic.BaseModel):
        from .._compat import model_dump

        return model_dump(data, exclude_unset=True, mode="json", exclude=getattr(data, "__api_exclude__", None))

    annotated_type = _get_annotated_type(annotation)
    if annotated_type is None:
        return data

    # ignore the first argument as it is the actual type
    annotations = get_args(annotated_type)[1:]
    for annotation in annotations:
        if isinstance(annotation, PropertyInfo) and annotation.format is not None:
            return await _async_format_data(data, annotation.format, annotation.format_template)

    return data


async def _async_format_data(data: object, format_: PropertyFormat, format_template: str | None) -> object:
    if isinstance(data, (date, datetime)):
        if format_ == "iso8601":
            return data.isoformat()

        if format_ == "custom" and format_template is not None:
            return data.strftime(format_template)

    if format_ == "base64" and is_base64_file_input(data):
        binary: str | bytes | None = None

        if isinstance(data, pathlib.Path):
            binary = await anyio.Path(data).read_bytes()
        elif isinstance(data, io.IOBase):
            binary = data.read()

            if isinstance(binary, str):
                binary = binary.encode()

        if not isinstance(binary, bytes):
            raise RuntimeError(f"Could not read bytes from {data}; Received {type(binary)}")

        return base64.b64encode(binary).decode("ascii")

    return data


async def _async_transform_typeddict(
    data: Mapping[str, object],
    expected_type: type,
) -> Mapping[str, object]:
    result: dict[str, object] = {}
    annotations = get_type_hints(expected_type, include_extras=True)
    for key, value in data.items():
        if not is_given(value):
            # we don't need to include omitted values here as they'll
            # be stripped out before the request is sent anyway
            continue

        type_ = annotations.get(key)
        if type_ is None:
            # we do not have a type annotation for this field, leave it as is
            result[key] = value
        elif type(value) is str and (type_ is str or _plain_text_field(type_)):
            result[key] = value
        else:
            result[_maybe_transform_key(key, type_)] = await _async_transform_recursive(value, annotation=type_)
    return result


@lru_cache(maxsize=8096)
def get_type_hints(
    obj: Any,
    globalns: dict[str, Any] | None = None,
    localns: Mapping[str, Any] | None = None,
    include_extras: bool = False,
) -> dict[str, Any]:
    return _get_type_hints(obj, globalns=globalns, localns=localns, include_extras=include_extras)


_cached_hints = get_type_hints
_hint_cache_info = cast(Any, get_type_hints).cache_info
