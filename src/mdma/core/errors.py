"""Errori destinati all'utente finale: il messaggio è già in italiano."""


class MdmaError(Exception):
    """Base di tutti gli errori che CLI e web mostrano così come sono."""


class MissingFileError(MdmaError):
    pass


class NotAFileError(MdmaError):
    pass


class UnreadableFileError(MdmaError):
    pass


class UnsupportedFormatError(MdmaError):
    pass


class CorruptFileError(MdmaError):
    pass


class EmptyFileError(MdmaError):
    pass


class DestinationExistsError(MdmaError):
    pass


class OutputError(MdmaError):
    pass


class InvalidOptionError(MdmaError):
    pass


class OcrError(MdmaError):
    pass


class OcrUnavailableError(OcrError):
    pass


class VideoError(MdmaError):
    pass


class NoSubtitlesError(VideoError):
    pass
