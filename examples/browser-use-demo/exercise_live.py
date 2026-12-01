"""Exercise real model booking against the disposable synthetic fixture only."""

from __future__ import annotations

import os
import time
import asyncio
import argparse

import httpx2 as httpx
from server import serve


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", choices=("responses", "decisions"), default="responses")
    args = parser.parse_args()
    model = "gpt-6.2-sol"
    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY before running the live test")
    async with (
        serve(api_key=os.environ["OPENAI_API_KEY"], models={args.api: model}) as app,
        httpx.AsyncClient(base_url=app.origin, trust_env=False) as client,
    ):
        client.headers["X-Demo-Token"] = app.token
        response = await client.post("/api/start", json={"taskId": "reservation", "api": args.api, "mode": "live"})
        response.raise_for_status()
        approved = False
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            response = await client.get("/api/state")
            response.raise_for_status()
            state = response.json()["run"]
            if state["approval"]:
                # This test authorizes only the fixed local reservation, never an external booking.
                response = await client.post(
                    "/api/approval",
                    json={
                        "runId": state["id"],
                        "ownerVersion": state["ownerVersion"],
                        "tabId": state["browser"]["tabId"],
                        "sequence": state["browser"]["sequence"],
                        "approvalId": state["approval"]["id"],
                        "approved": True,
                    },
                )
                response.raise_for_status()
                approved = True
            if state["owner"] == "stopped" and not state["closing"]:
                assert approved and state["requests"] > 0, "No live approved booking occurred"
                assert state["result"] == "verified" and not state["uncertainEffects"], "Booking was not verified"
                # The app verifies the actual saved fields and confirmation, not model claims.
                saved = state["fixture"]["results"]
                assert saved["confirmation"] == "TABLE-204", "Missing saved confirmation"
                assert saved["fields"] == {
                    "Guest name": "Ada",
                    "Party size": "2",
                    "Time": "18:00",
                    "Seating": "Indoor",
                }, "Saved reservation fields differ from the requested booking"
                assert state["status"] == "complete", "Booking or cleanup did not complete"
                print("PASS live booking: approval, saved fields, confirmation, cleanup")
                return
            await asyncio.sleep(0.1)
        raise TimeoutError("Live booking did not complete")


if __name__ == "__main__":
    asyncio.run(main())
