# magpi/_honest.py
"""No silent fakes (Dec 4 2026, Chris + Gem). MagPI feeds science and public maps, so a tool that isn't really
implemented must fail loudly instead of writing placeholder files or invented numbers.

MagPINotImplemented subclasses BOTH AttributeError (so hasattr(), getattr(default) and `from magpi import submodule`
keep working) and NotImplementedError (so the reason is plain).

    from ._honest import not_implemented

    @not_implemented("needs astropy; the old body wrote a text file posing as a raster")
    def IngestFITS(...): ...   # draft body kept below for whoever builds the real thing
"""
import functools


class MagPINotImplemented(AttributeError, NotImplementedError):
    """A MagPI / arcpy name that has no real implementation yet."""


def not_implemented(reason):
    def wrap(fn):
        @functools.wraps(fn)
        def stub(*args, **kwargs):
            raise MagPINotImplemented(f"{fn.__module__}.{fn.__name__} is not implemented yet: {reason}")
        stub.__magpi_not_implemented__ = reason
        return stub
    return wrap
