"""Domain service — intentionally free of HTTP adapters."""


class Service:
    def run(self) -> str:
        return "ok"
