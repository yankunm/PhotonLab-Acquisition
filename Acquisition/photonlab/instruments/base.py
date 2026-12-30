from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class Channel:
    name: str
    unit: str
    label: str


@dataclass
class InstrumentInfo:
    instrument_id: str
    manufacturer: str
    model: str
    serial: str = ""
    capabilities: List[str] = field(default_factory=list)


class Instrument(ABC):

    @abstractmethod
    def connect(self):
        pass

    @abstractmethod
    def disconnect(self):
        pass

    @abstractmethod
    def identity(self) -> InstrumentInfo:
        pass

    @abstractmethod
    def read_settings(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def apply_settings(self, settings: Dict[str, Any]):
        pass

    @abstractmethod
    def channels(self) -> List[Channel]:
        pass

    @abstractmethod
    def read(self) -> Dict[str, Any]:
        pass
