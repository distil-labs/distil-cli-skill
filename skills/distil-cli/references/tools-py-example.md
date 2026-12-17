# Worked example: a tools.py port

This example ports the tools of a small invented project to one `tools.py`. The project is the assistant of a plant nursery: it finds plants, takes orders and books deliveries. The agent framework `toolharbor` and the courier SDK `routeline` are invented too. Every result and every difference below is real output: the original files ran with a stand-in for `toolharbor` and a fake `routeline` client that holds the courier's data in memory, and the port ran in a real worker.

The example shows each porting problem of the workflow at least once:

| Problem | Where it shows |
| --- | --- |
| Two source files whose tools share state | `place_order` in `catalog_tools.py` writes the orders that `get_order` and `book_delivery` in `delivery_tools.py` read |
| A framework decorator and an injected context, with `async def` tools | `@tool` and `ctx: ToolContext` on every tool |
| A client for a network API | `RoutelineClient`, which becomes a shim over `_state["courier"]` |
| Reference data as constants, changed data in the state | `PLANTS` stays a constant, `STOCK` moves to `_state["stock"]` |
| A helper with the same name in both files | `format_price`, renamed `catalog_format_price` and `delivery_format_price` |
| A tool that uses `uuid4` and the clock | `place_order` |
| A failure returned as a value, and one raised | `place_order` returns `{"error": ...}`, `list_delivery_slots` lets `RoutelineError` rise |

The plants fit in a short literal. § Data in tools_data/: a SQLite database shows a second, smaller file whose data does not.

## The original project

The input to workflow step 1, the inventory.

`toolharbor` registers a tool with `@tool` and injects a `ToolContext` as its first argument. `ctx.store` is a dict that lives as long as the conversation. If a tool raises, `toolharbor` sends the model `{"error": "<type>: <message>"}`. `routeline` is the courier's SDK. Its client calls the courier's HTTP API: `get_slots(postcode)` returns the free slots of a postcode, and `create_booking(slot_id, reference)` books one and returns the booking id that the courier made. Both raise `RoutelineError` when the courier refuses.

`catalog_tools.py`:

```python
from datetime import datetime, timezone
from uuid import uuid4

from toolharbor import ToolContext, tool

PLANTS = {
    "boston-fern": {"name": "Boston fern", "price_cents": 1800, "light": "indirect"},
    "maidenhair-fern": {"name": "Maidenhair fern", "price_cents": 1600, "light": "shade"},
    "fiddle-leaf-fig": {"name": "Fiddle-leaf fig", "price_cents": 4500, "light": "bright"},
    "snake-plant": {"name": "Snake plant", "price_cents": 2200, "light": "any"},
}

STOCK = {"boston-fern": 6, "maidenhair-fern": 0, "fiddle-leaf-fig": 1, "snake-plant": 10}


def format_price(cents):
    return f"€{cents / 100:.2f}"


@tool
async def search_plants(ctx: ToolContext, query: str) -> list:
    matches = []
    for plant_id, plant in PLANTS.items():
        if query.lower() in plant["name"].lower():
            matches.append(
                {
                    "plant_id": plant_id,
                    "name": plant["name"],
                    "price": format_price(plant["price_cents"]),
                    "light": plant["light"],
                    "in_stock": STOCK[plant_id],
                }
            )
    return matches


@tool
async def place_order(ctx: ToolContext, plant_id: str, quantity: int) -> dict:
    plant = PLANTS.get(plant_id)
    if plant is None:
        return {"error": f"unknown plant {plant_id}"}
    if STOCK[plant_id] < quantity:
        return {"error": f"only {STOCK[plant_id]} left of {plant['name']}"}
    STOCK[plant_id] -= quantity
    order_id = uuid4().hex[:8]
    orders = ctx.store.setdefault("orders", {})
    orders[order_id] = {
        "plant_id": plant_id,
        "quantity": quantity,
        "total_cents": plant["price_cents"] * quantity,
        "status": "placed",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return {"order_id": order_id, "total": format_price(plant["price_cents"] * quantity)}
```

`delivery_tools.py`:

```python
import os

from routeline import RoutelineClient
from toolharbor import ToolContext, tool

courier = RoutelineClient(api_key=os.environ["ROUTELINE_API_KEY"])


def format_price(cents):
    return f"{cents / 100:.2f} EUR"


@tool
async def get_order(ctx: ToolContext, order_id: str) -> dict:
    order = ctx.store.setdefault("orders", {}).get(order_id)
    if order is None:
        return {"error": f"no order {order_id}"}
    return {
        "order_id": order_id,
        "status": order["status"],
        "quantity": order["quantity"],
        "total": format_price(order["total_cents"]),
    }


@tool
async def list_delivery_slots(ctx: ToolContext, postcode: str) -> list:
    slots = await courier.get_slots(postcode)
    return [
        {
            "slot_id": slot["slot_id"],
            "window": slot["window"],
            "fee": format_price(slot["fee_cents"]),
        }
        for slot in slots
    ]


@tool
async def book_delivery(ctx: ToolContext, order_id: str, slot_id: str) -> dict:
    order = ctx.store.setdefault("orders", {}).get(order_id)
    if order is None:
        return {"error": f"no order {order_id}"}
    booking = await courier.create_booking(slot_id, reference=order_id)
    order["status"] = "delivery booked"
    order["booking_id"] = booking["booking_id"]
    return {
        "booking_id": booking["booking_id"],
        "window": booking["window"],
        "fee": format_price(booking["fee_cents"]),
    }
```

The job description has one schema per tool: `search_plants(query)`, `place_order(plant_id, quantity)`, `get_order(order_id)`, `list_delivery_slots(postcode)` and `book_delivery(order_id, slot_id)`.

## Approval 1: the port plan

◆ Workflow step 4. The agent shows this summary of steps 1 to 3, and the user approves or corrects it before any tool is written.

> Tools in scope: `search_plants` and `place_order` from `catalog_tools.py`, `get_order`, `list_delivery_slots` and `book_delivery` from `delivery_tools.py`. No tool name is in both files.
>
> Dependencies: `toolharbor` (framework) becomes shims named `ToolContext` and `tool`. `routeline` (network service) becomes a shim `RoutelineClient` over the state. The tools change to `def`, because no tool awaits real I/O after the port.
>
> Renames: `format_price` is in both files and does different things (`€18.00` and `18.00 EUR`). It becomes `catalog_format_price` and `delivery_format_price`.
>
> State: `{"stock": {plant_id: count}, "orders": {order_id: order}, "courier": {"slots": {postcode: [slot]}, "bookings": {booking_id: booking}}}`. `STOCK` moves into the state, because `place_order` changes it. In the original it is one dict for the whole process, so every conversation shares the stock. In the port each dialogue starts from its own `initial_state`. `PLANTS` stays a constant, because no tool changes it.
>
> Errors: `place_order`, `get_order` and `book_delivery` return `{"error": ...}` for an unknown plant, too little stock or an unknown order, as in production. `list_delivery_slots` and `book_delivery` let `RoutelineError` rise when the courier refuses. In production `toolharbor` catches it and sends the model `{"error": "RoutelineError: <message>"}`. If the port raises too, the worker sends the model `Error: RoutelineError: <message>` and throws away the state changes of the call. Choose one: the port raises and you accept the worker's format, or the port catches `RoutelineError` in the two tools and returns the same dict as `toolharbor`.
>
> Shim answers that the original code does not show: an unknown postcode raises `RoutelineError("no service in postcode <postcode>")`. A slot that is unknown or booked raises `RoutelineError("slot <slot_id> is not available")`. A booking id is `"bk_"` and 10 hex digits, drawn from `uuid4`.

Sample answer: "Approved. Let the port raise: the model reads the same type and message. Those are the courier's messages."

## The port

Workflow steps 5 to 7. The bodies stay as close to the original as the contract (`tools-py-contract.md`) allows, and the shims hold the changes. Each body that used `ctx` or `courier` starts with a line that builds them from `_state`.

`tools.py`:

```python
"""The nursery assistant's tools, ported from catalog_tools.py and delivery_tools.py."""

import copy
from datetime import datetime, timezone
from uuid import uuid4

# --- Shims -------------------------------------------------------------------------------------


class ToolContext:
    """Stands in for toolharbor.ToolContext. `store` is the dialogue's state."""

    def __init__(self, state):
        self.store = state


def tool(function):
    """Stands in for toolharbor.tool. The tools need no registry, so it changes nothing."""
    return function


class RoutelineError(Exception):
    """Stands in for routeline.RoutelineError, with the messages of the courier's API."""


class RoutelineClient:
    """Stands in for routeline.RoutelineClient. It reads and writes the courier's data in the
    state instead of calling the courier's API."""

    def __init__(self, state):
        self.data = state["courier"]

    def get_slots(self, postcode):
        if postcode not in self.data["slots"]:
            raise RoutelineError(f"no service in postcode {postcode}")
        booked = {booking["slot_id"] for booking in self.data["bookings"].values()}
        return [slot for slot in self.data["slots"][postcode] if slot["slot_id"] not in booked]

    def create_booking(self, slot_id, reference):
        booked = {booking["slot_id"] for booking in self.data["bookings"].values()}
        for slots in self.data["slots"].values():
            for slot in slots:
                if slot["slot_id"] == slot_id and slot_id not in booked:
                    booking_id = "bk_" + uuid4().hex[:10]
                    self.data["bookings"][booking_id] = {"slot_id": slot_id, "reference": reference}
                    return {
                        "booking_id": booking_id,
                        "window": slot["window"],
                        "fee_cents": slot["fee_cents"],
                    }
        raise RoutelineError(f"slot {slot_id} is not available")


# --- Reference data: no call changes it --------------------------------------------------------

PLANTS = {
    "boston-fern": {"name": "Boston fern", "price_cents": 1800, "light": "indirect"},
    "maidenhair-fern": {"name": "Maidenhair fern", "price_cents": 1600, "light": "shade"},
    "fiddle-leaf-fig": {"name": "Fiddle-leaf fig", "price_cents": 4500, "light": "bright"},
    "snake-plant": {"name": "Snake plant", "price_cents": 2200, "light": "any"},
}


def init_state(initial_state):
    state = copy.deepcopy(
        {
            "stock": initial_state["stock"],
            "orders": initial_state.get("orders", {}),
            "courier": initial_state["courier"],
        }
    )
    if not all(type(count) is int and count >= 0 for count in state["stock"].values()):
        raise ValueError("every stock count must be an int of 0 or more")
    if not {"slots", "bookings"} <= state["courier"].keys():
        raise ValueError("courier must have slots and bookings")
    return state


# --- catalog_tools.py --------------------------------------------------------------------------


def catalog_format_price(cents):
    return f"€{cents / 100:.2f}"


@tool
def search_plants(_state, query: str) -> list:
    ctx = ToolContext(_state)
    matches = []
    for plant_id, plant in PLANTS.items():
        if query.lower() in plant["name"].lower():
            matches.append(
                {
                    "plant_id": plant_id,
                    "name": plant["name"],
                    "price": catalog_format_price(plant["price_cents"]),
                    "light": plant["light"],
                    "in_stock": ctx.store["stock"][plant_id],
                }
            )
    return matches


@tool
def place_order(_state, plant_id: str, quantity: int) -> dict:
    ctx = ToolContext(_state)
    plant = PLANTS.get(plant_id)
    if plant is None:
        return {"error": f"unknown plant {plant_id}"}
    if ctx.store["stock"][plant_id] < quantity:
        return {"error": f"only {ctx.store['stock'][plant_id]} left of {plant['name']}"}
    ctx.store["stock"][plant_id] -= quantity
    order_id = uuid4().hex[:8]
    orders = ctx.store.setdefault("orders", {})
    orders[order_id] = {
        "plant_id": plant_id,
        "quantity": quantity,
        "total_cents": plant["price_cents"] * quantity,
        "status": "placed",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return {"order_id": order_id, "total": catalog_format_price(plant["price_cents"] * quantity)}


# --- delivery_tools.py -------------------------------------------------------------------------


def delivery_format_price(cents):
    return f"{cents / 100:.2f} EUR"


@tool
def get_order(_state, order_id: str) -> dict:
    ctx = ToolContext(_state)
    order = ctx.store.setdefault("orders", {}).get(order_id)
    if order is None:
        return {"error": f"no order {order_id}"}
    return {
        "order_id": order_id,
        "status": order["status"],
        "quantity": order["quantity"],
        "total": delivery_format_price(order["total_cents"]),
    }


@tool
def list_delivery_slots(_state, postcode: str) -> list:
    courier = RoutelineClient(_state)
    slots = courier.get_slots(postcode)
    return [
        {
            "slot_id": slot["slot_id"],
            "window": slot["window"],
            "fee": delivery_format_price(slot["fee_cents"]),
        }
        for slot in slots
    ]


@tool
def book_delivery(_state, order_id: str, slot_id: str) -> dict:
    ctx = ToolContext(_state)
    courier = RoutelineClient(_state)
    order = ctx.store.setdefault("orders", {}).get(order_id)
    if order is None:
        return {"error": f"no order {order_id}"}
    booking = courier.create_booking(slot_id, reference=order_id)
    order["status"] = "delivery booked"
    order["booking_id"] = booking["booking_id"]
    return {
        "booking_id": booking["booking_id"],
        "window": booking["window"],
        "fee": delivery_format_price(booking["fee_cents"]),
    }
```

`initial_state.json`, the state that a test dialogue starts from. The order `7f3a9c21` stands for an order that the customer placed earlier, so that the delivery tools have an order to work on:

```json
{
  "stock": {"boston-fern": 6, "maidenhair-fern": 0, "fiddle-leaf-fig": 1, "snake-plant": 10},
  "orders": {
    "7f3a9c21": {"plant_id": "snake-plant", "quantity": 2, "total_cents": 4400, "status": "placed", "created_at": "2026-11-30T10:12:00+00:00"}
  },
  "courier": {
    "slots": {
      "N1 4AB": [
        {"slot_id": "n1-tue-am", "window": "Tue 09:00-12:00", "fee_cents": 450},
        {"slot_id": "n1-tue-pm", "window": "Tue 13:00-17:00", "fee_cents": 450}
      ]
    },
    "bookings": {}
  }
}
```

In step 7, a test script imported the port under `python3 -S` and ran every call of Approval 2 through `run_call`. `check_state` and `check_result` passed after every call, and no call raised `PortBreak`.

## Approval 2: the test calls

◆ Workflow step 8.1. The agent shows the calls that the comparison runs, and the user adds the edge cases that they know from production. The calls run in this order, on one state.

| # | Call | What it tests |
| --- | --- | --- |
| 1 | `search_plants(query="fern")` | a search that finds two plants, one out of stock |
| 2 | `place_order(plant_id="boston-fern", quantity=2)` | an order that succeeds: stock goes down, a new order with a new id and the time |
| 3 | `place_order(plant_id="fiddle-leaf-fig", quantity=3)` | too little stock: an error returned as a value |
| 4 | `place_order(plant_id="cactus", quantity=1)` | an unknown plant: an error returned as a value |
| 5 | `get_order(order_id="7f3a9c21")` | an order from the initial state |
| 6 | `get_order(order_id="0000")` | an unknown order: an error returned as a value |
| 7 | `list_delivery_slots(postcode="N1 4AB")` | the free slots of a postcode |
| 8 | `list_delivery_slots(postcode="ZZ9 9ZZ")` | an unknown postcode: the courier raises |
| 9 | `book_delivery(order_id="7f3a9c21", slot_id="n1-tue-am")` | a booking: the order and the courier's bookings change |
| 10 | `book_delivery(order_id="7f3a9c21", slot_id="n1-tue-am")` | the same slot again: the courier raises |
| 11 | `list_delivery_slots(postcode="N1 4AB")` | the slots after the booking: the booked slot is gone |

Sample answer: "Add two calls: book the same slot twice, and list the slots after a booking. Customers do both." The agent adds calls 10 and 11.

## Approval 3: the differences

◆ Workflow step 10. In step 8.2 the agent ran the calls through the original and through the port. The original ran with a stand-in for `toolharbor`, and with the logic of the port's `RoutelineClient` shim in place of the courier's client, so no call reached the courier. Calls 7 to 11 therefore compare the tool bodies only. The courier's answers come from Approval 1, or from the customer's traces when they have them. The agent shows every difference that remains and every change to a tool body outside the shims. The user marks each one as acceptable or as a bug.

The differences in results and state:

| Calls | Original | Port | Sample decision |
| --- | --- | --- | --- |
| 2 `place_order` | `"order_id": "6af0d05f"`, and the order is stored under that id | `"order_id": "8e99cae6"`, stored under that id | Acceptable: a new id from the seeded `uuid4` |
| 9 `book_delivery` | `"booking_id": "bk_718bcac386"`, in the courier's bookings and in the order | `"booking_id": "bk_d9250d696a"`, in the same two places | Acceptable: in production the courier makes the id |
| 8 `list_delivery_slots` | the result `{"error": "RoutelineError: no service in postcode ZZ9 9ZZ"}` | the text `Error: RoutelineError: no service in postcode ZZ9 9ZZ` | Acceptable: the model reads the same type and message |
| 10 `book_delivery` | the result `{"error": "RoutelineError: slot n1-tue-am is not available"}` | the text `Error: RoutelineError: slot n1-tue-am is not available` | Acceptable: the model reads the same type and message |

The `created_at` of the new order matched, because both runs read the clock in the same second. `place_order` reads the clock, so `created_at` can differ in another run.

If the user had marked the error format as a bug, the port would catch `RoutelineError` in the two tools and return the same dict as `toolharbor`. The state changes of such a call would then stay, as they do in the original.

The changes to the tool bodies outside the shims:

| Change | Tools | Sample decision |
| --- | --- | --- |
| `async def name(ctx: ToolContext, ...)` became `def name(_state, ...)`, and each `await` went | all five | Acceptable |
| A first line builds `ctx = ToolContext(_state)` or `courier = RoutelineClient(_state)` | all five | Acceptable |
| `STOCK[plant_id]` became `ctx.store["stock"][plant_id]` | `search_plants`, `place_order` | Acceptable: the stock is now per dialogue |
| `format_price` became `catalog_format_price` or `delivery_format_price` | all five | Acceptable: the behavior stays |

With no bug marked, the port goes to the upload (workflow step 11).

## Data in tools_data/: a SQLite database

A second example, not part of the port. A web shop's order tools read a database of 2,000 customers and 8,000 orders, too large for a literal in `tools.py`. A build script writes `tools_data/shop.db` and the docstring of `tools.py` from the same data, so the description cannot drift from the database. The scenario writer reads the docstring, `SCHEMA` and `SAMPLE_ORDERS`, and the line "`tools_data/shop.db` (2.1 MB)". It never reads the database. Each query opens the file read-only and closes it before the call returns. A refund changes the dialogue's state, not the database, and `get_order` reads both.

The part of `build_tools_py.py` that writes the database. `PRAGMA journal_mode=DELETE` puts the file in rollback mode, because a file in WAL mode is rejected:

```python
def write_database(customers, orders, path=Path("tools_data/shop.db")):
    path.parent.mkdir(exist_ok=True)
    path.unlink(missing_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.executescript(SCHEMA)
    connection.executemany("INSERT INTO customers VALUES (?, ?, ?)", customers)
    connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", orders)
    connection.commit()
    connection.close()
```

`tools.py`:

```python
"""Order tools over a read-only SQLite database of a web shop.

tools_data/shop.db holds 2,000 customers (ids C00000 to C01999) and 8,000 orders (ids O000000
to O007999) placed in 2026. Order statuses: cancelled, delivered, placed, shipped. Every
dialogue sees the same database. The state holds what changes in a dialogue: the refunds
requested. Generated by build_tools_py.py from shop.db. Do not edit it by hand.
"""

import sqlite3
from pathlib import Path

DATABASE = Path(__file__).with_name("tools_data") / "shop.db"
SCHEMA = """
CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT, email TEXT);
CREATE TABLE orders (id TEXT PRIMARY KEY, customer_id TEXT REFERENCES customers (id), status TEXT, total_eur REAL, placed_on TEXT);
"""
SAMPLE_ORDERS = [
    {"id": "O000000", "customer_id": "C00984", "status": "cancelled", "total_eur": 26.4, "placed_on": "2026-01-02"},
    {"id": "O004127", "customer_id": "C01530", "status": "shipped", "total_eur": 112.0, "placed_on": "2026-06-18"},
    {"id": "O007999", "customer_id": "C00017", "status": "placed", "total_eur": 8.9, "placed_on": "2026-12-14"},
]


def _query(sql, parameters):
    connection = sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro&immutable=1", uri=True)
    try:
        return connection.execute(sql, parameters).fetchall()
    finally:
        connection.close()


def init_state(initial_state):
    """The state is {"refunds": [order_id, ...]}, the orders with a refund requested in this
    dialogue. It defaults to no refunds."""
    return {"refunds": list(initial_state.get("refunds", []))}


def get_order(_state, order_id):
    rows = _query("SELECT id, status, total_eur FROM orders WHERE id = ?", (order_id,))
    if not rows:
        return {"error": "no such order"}
    order_id, status, total_eur = rows[0]
    refunded = order_id in _state["refunds"]
    return {"id": order_id, "status": "refund requested" if refunded else status, "total_eur": total_eur}


def request_refund(_state, order_id):
    if not _query("SELECT 1 FROM orders WHERE id = ?", (order_id,)):
        return {"error": "no such order"}
    _state["refunds"].append(order_id)
    return {"ok": True}
```

The Dataset directory holds `tools.py` next to `tools_data/shop.db`. The rules behind each choice: `tools-py-writing-rules.md` § Use SQLite read-only.
