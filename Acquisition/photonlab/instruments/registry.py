from .thorlabs_adapter import ThorlabsInstrument
from .toptica_adapter import TopticaInstrument


class InstrumentRegistry:

    def __init__(self):
        self._factories = {}

    def register(self, name, factory):
        if name in self._factories:
            raise ValueError(f"Already registered: {name}")

        self._factories[name] = factory

    def unregister(self, name):
        del self._factories[name]

    def available(self):
        return list(self._factories)

    def create(self, name):
        if name not in self._factories:
            raise ValueError(f"Unknown instrument: {name}")

        return self._factories[name]()


def default_registry():
    registry = InstrumentRegistry()

    registry.register("toptica", TopticaInstrument)
    registry.register("thorlabs", ThorlabsInstrument)

    return registry
