"""The errors CGE-Core raises, and what each one means."""


class CGEError(RuntimeError):
    """Base class of every error that CGE-Core raises deliberately."""


class WorkflowError(CGEError):
    """A step was asked for in a state where it cannot be done.

    Example: solving a scenario whose closure leaves the model with more
    unknowns than equations.
    """


class ComponentError(CGEError):
    """A named variable, parameter or index cannot be used as requested.

    Example: asking for a variable that does not exist, or trying to change a
    parameter that calibration fixes.
    """


class DataValidationError(CGEError, ValueError):
    """The input data cannot describe an economy this model can calibrate to.

    Example: a social accounting matrix whose row and column totals differ.
    """


class SolveError(CGEError):
    """The solver failed or the returned solution failed numerical validation.

    ``results`` holds whatever the solver did return, for diagnosis.
    """

    def __init__(self, message, results=None):
        super().__init__(message)
        self.results = results
