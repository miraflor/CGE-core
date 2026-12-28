"""The error raised for a model document that cannot be read or is inconsistent."""


class CGESpecError(ValueError):
    """A problem in a model document, with the place where it was found.

    The message starts with ``path:line:column``, the form in which editors
    recognise a location.
    """

    def __init__(self, message, *, path="<model>", line=1, column=1):
        super().__init__(message)
        self.path = path
        self.line = line
        self.column = column

    def __str__(self):
        return f"{self.path}:{self.line}:{self.column}\n\n{super().__str__()}"
