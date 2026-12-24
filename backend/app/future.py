"""Future modules share the data model and are not simulated here."""


class NotInPrototype(RuntimeError):
    pass


def refuse(module: str) -> None:
    raise NotInPrototype(
        f"{module} is outside this prototype. RESCUE GRID does not dispatch vehicles, "
        "forecast hazards as fact, allocate relief stocks, or connect to live emergency systems."
    )
