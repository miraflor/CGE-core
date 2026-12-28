"""The bundled CGE models."""
from .camcge import CamCGE
from .ifpri import IFPRICGE
from .simple import SimpleCGE
from .standard import StandardCGE

__all__ = ["CamCGE", "IFPRICGE", "SimpleCGE", "StandardCGE"]
