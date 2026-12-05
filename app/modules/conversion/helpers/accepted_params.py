"""The reconstruction of the parameters the inspection accepted.

The inspection publishes the accepted parameters as a plain dictionary, so the
capabilities that read them rebuild the request from that dictionary. The
reconstruction lives here so the project carries one of them.
"""

from app.core.params import Params


def accepted_params(inspected: dict) -> Params:
    """Return the parameters the inspection accepted.

    An inspection made without a request accepts the defaults of the library,
    so a request that was never made is read as the default one.
    """
    accepted = inspected["params"]
    if accepted is None:
        return Params()
    return Params(**accepted)


__all__ = ["accepted_params"]
