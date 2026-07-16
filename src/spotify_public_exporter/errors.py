"""Application-specific exceptions."""


class SpotifyExporterError(Exception):
    """Base exception for expected exporter failures."""


class InvalidPlaylistInputError(SpotifyExporterError):
    """The supplied value is not a supported Spotify playlist reference."""


class BrowserStartupError(SpotifyExporterError):
    """Chromium could not be started."""


class RequestCaptureError(SpotifyExporterError):
    """No safe, usable anonymous playlist request could be captured."""


class SpotifyResponseError(SpotifyExporterError):
    """Spotify returned an error or an unsupported response shape."""


class PlaylistUnavailableError(SpotifyExporterError):
    """The playlist is unavailable, private, missing, or requires authentication."""


class RateLimitedError(SpotifyResponseError):
    """Spotify continued to rate-limit requests after retry handling."""


class PlaylistChangedError(SpotifyResponseError):
    """The playlist changed while its pages were being retrieved."""


class CoverDownloadError(SpotifyExporterError):
    """A playlist cover could not be downloaded safely."""


class ExportError(SpotifyExporterError):
    """An output file could not be written."""


class InvalidProfileInputError(SpotifyExporterError):
    """The supplied value is not a supported public Spotify profile URL."""


class ProfileDiscoveryError(SpotifyExporterError):
    """A public profile could not be discovered reliably."""


class InputFileError(SpotifyExporterError):
    """A batch input file could not be parsed safely."""
