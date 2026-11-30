"""Small binding for libmpv's client and software render APIs."""

import ctypes as C
from pathlib import Path


class MpvError(RuntimeError):
    """libmpv could not start or complete an operation."""


class _RenderParam(C.Structure):
    _fields_ = [("type", C.c_int), ("data", C.c_void_p)]


class _Event(C.Structure):
    _fields_ = [("id", C.c_int), ("error", C.c_int), ("reply", C.c_uint64), ("data", C.c_void_p)]


class _EndFile(C.Structure):
    _fields_ = [("reason", C.c_int), ("error", C.c_int)]


class _Log(C.Structure):
    _fields_ = [("prefix", C.c_char_p), ("level", C.c_char_p), ("text", C.c_char_p)]


class Mpv:
    FILE_LOADED = 8
    END_FILE = 7
    COMMAND_REPLY = 5
    VIDEO_RECONFIG = 17
    END_ERROR = 4

    def __init__(self, library: Path, *, audio_output: str | None = None) -> None:
        try:
            self._dll = C.CDLL(str(library), winmode=0x1100)
            self._bind()
        except (OSError, AttributeError) as error:
            raise MpvError(f"Could not load the configured libmpv library: {error}") from error
        if self._dll.mpv_client_api_version() >> 16 != 2:
            raise MpvError("The configured library must provide libmpv client API version 2.")
        self._handle = self._dll.mpv_create()
        self._render = C.c_void_p()
        self._buffer = None
        self._size = (0, 0)
        self.renderer_version = ""
        self.font_selection = ""
        self.last_error = ""
        if not self._handle:
            raise MpvError("Could not create a libmpv player.")
        try:
            options = {
                "config": "no", "load-scripts": "no", "osc": "no", "ytdl": "no",
                "autoload-files": "no", "access-references": "no",
                "demuxer-lavf-o": "protocol_whitelist=file",
                "sid": "no", "embeddedfonts": "no", "sub-ass": "yes", "sub-fix-timing": "no",
                "osd-level": "0",
                "vo": "libmpv", "pause": "yes", "keep-open": "yes",
                "rebase-start-time": "no", "hr-seek-framedrop": "no",
                "video-timing-offset": "0", "hwdec": "no",
                "demuxer-max-bytes": "33554432", "demuxer-max-back-bytes": "8388608",
                "input-default-bindings": "no", "input-media-keys": "no",
                "save-position-on-quit": "no", "terminal": "no",
            }
            if audio_output is not None:
                options["ao"] = audio_output
            for name, value in options.items():
                self._check(self._dll.mpv_set_option_string(self._handle, name.encode(), value.encode()), name)
            # load-scripts controls user scripts. Disable mpv's built-in Lua UI separately.
            for name in (
                "load-stats-overlay", "load-console", "load-osd-console", "load-commands",
                "load-auto-profiles", "load-select", "load-context-menu", "load-positioning",
            ):
                code = self._dll.mpv_set_option_string(self._handle, name.encode(), b"no")
                if code != -5:  # This built-in option may be absent in an older or Lua-free build.
                    self._check(code, name)
            self._check(self._dll.mpv_initialize(self._handle), "Start libmpv")
            self._dll.mpv_request_log_messages(self._handle, b"v")
            self._check(self._dll.mpv_render_context_create(
                C.byref(self._render), self._handle,
                (_RenderParam * 2)(_RenderParam(1, C.cast(C.c_char_p(b"sw"), C.c_void_p))),
            ), "Create a software render target")
        except BaseException:
            self.close()
            raise

    def _bind(self) -> None:
        pointer, string, integer = C.c_void_p, C.c_char_p, C.c_int
        entries = {
            "mpv_client_api_version": (C.c_ulong, []),
            "mpv_create": (pointer, []),
            "mpv_initialize": (integer, [pointer]),
            "mpv_terminate_destroy": (None, [pointer]),
            "mpv_free": (None, [pointer]),
            "mpv_error_string": (string, [integer]),
            "mpv_set_option_string": (integer, [pointer, string, string]),
            "mpv_get_property_string": (pointer, [pointer, string]),
            "mpv_get_property": (integer, [pointer, string, integer, pointer]),
            "mpv_request_log_messages": (integer, [pointer, string]),
            "mpv_wait_event": (C.POINTER(_Event), [pointer, C.c_double]),
            "mpv_command": (integer, [pointer, C.POINTER(string)]),
            "mpv_command_async": (integer, [pointer, C.c_uint64, C.POINTER(string)]),
            "mpv_render_context_create": (integer, [C.POINTER(pointer), pointer, C.POINTER(_RenderParam)]),
            "mpv_render_context_free": (None, [pointer]),
            "mpv_render_context_update": (C.c_uint64, [pointer]),
            "mpv_render_context_render": (integer, [pointer, C.POINTER(_RenderParam)]),
        }
        for name, (result, arguments) in entries.items():
            function = getattr(self._dll, name)
            function.restype = result
            function.argtypes = arguments

    def error(self, code: int) -> str:
        return self._dll.mpv_error_string(code).decode("utf-8", errors="replace")

    def _check(self, code: int, operation: str) -> None:
        if code < 0:
            raise MpvError(f"{operation}: {self.error(code)}")

    def command(self, *args: str, reply: int | None = None) -> None:
        argv = (C.c_char_p * (len(args) + 1))(*(arg.encode("utf-8") for arg in args))
        code = (
            self._dll.mpv_command(self._handle, argv) if reply is None
            else self._dll.mpv_command_async(self._handle, reply, argv)
        )
        self._check(code, args[0])

    def text(self, name: str) -> str | None:
        address = self._dll.mpv_get_property_string(self._handle, name.encode())
        if not address:
            return None
        try:
            return C.string_at(address).decode("utf-8", errors="replace")
        finally:
            self._dll.mpv_free(address)

    def number(self, name: str) -> float | None:
        value = C.c_double()
        if self._dll.mpv_get_property(self._handle, name.encode(), 5, C.byref(value)) < 0:
            return None
        return value.value

    def events(self):
        for _ in range(96):
            event = self._dll.mpv_wait_event(self._handle, 0).contents
            if not event.id:
                break
            if event.id == 2:
                log = C.cast(event.data, C.POINTER(_Log)).contents
                message = log.text.decode("utf-8", errors="replace").strip()
                if message.startswith(("libass API version:", "libass version:", "libass source:")):
                    if message not in self.renderer_version:
                        self.renderer_version = " · ".join(filter(None, (self.renderer_version, message)))
                if message.startswith("fontselect:"):
                    self.font_selection = message[:400]
                if log.level in (b"error", b"fatal"):
                    self.last_error = message[:400]
                continue
            reason, error = None, event.error
            if event.id == self.END_FILE and event.data:
                end = C.cast(event.data, C.POINTER(_EndFile)).contents
                reason, error = end.reason, end.error
            yield event.id, event.reply, reason, error

    def has_frame(self) -> bool:
        return bool(self._dll.mpv_render_context_update(self._render) & 1)

    def render(self, width: int, height: int) -> tuple[memoryview, int]:
        stride = (width * 4 + 63) & ~63
        length = stride * height
        if self._size != (width, height):
            self._buffer = C.create_string_buffer(length + 63)
            self._size = (width, height)
        address = (C.addressof(self._buffer) + 63) & ~63
        size = (C.c_int * 2)(width, height)
        pitch = C.c_size_t(stride)
        blocking = C.c_int(0)
        parameters = (_RenderParam * 6)(
            _RenderParam(17, C.addressof(size)),
            _RenderParam(18, C.cast(C.c_char_p(b"bgr0"), C.c_void_p)),
            _RenderParam(19, C.addressof(pitch)),
            _RenderParam(20, address),
            _RenderParam(12, C.addressof(blocking)),
        )
        self._check(self._dll.mpv_render_context_render(self._render, parameters), "Render frame")
        return memoryview((C.c_ubyte * length).from_address(address)).cast("B"), stride

    def close(self) -> None:
        if self._render:
            self._dll.mpv_render_context_free(self._render)
            self._render = C.c_void_p()
        if self._handle:
            self._dll.mpv_terminate_destroy(self._handle)
            self._handle = None
        self._buffer = None
