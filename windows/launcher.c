/* Cebirci PDF — Sıfır CRT bağımlı, tek süreçli ve hızlı IPC destekli 64-bit Windows GUI başlatıcısı.
 *
 * 1) Sıcak açılış (<10 ms): Uygulama zaten açıksa Python yorumlayıcısını hiç başlatmadan
 *    doğrudan Win32 Named Pipe (\\.\pipe\cebirci-pdf-<user>) üzerinden PDF yolunu iletir.
 * 2) Soğuk açılış (tek süreç): python312.dll içindeki Py_Main'i doğrudan bu süreçte çalıştırır;
 *    ikinci bir pythonw.exe süreci oluşturmaz.
 */

typedef unsigned short WCHAR;
typedef unsigned int DWORD;
typedef int BOOL;
typedef void *HANDLE;

#define INVALID_HANDLE_VALUE ((HANDLE)(long long)-1)
#define GENERIC_READ         0x80000000U
#define GENERIC_WRITE        0x40000000U
#define OPEN_EXISTING        3U
#define ERROR_PIPE_BUSY      231U
#define CP_UTF8              65001U
#define ASFW_ANY             0xFFFFFFFFU

__declspec(dllimport) DWORD __stdcall GetModuleFileNameW(
    HANDLE hModule, WCHAR *lpFilename, DWORD nSize
);
__declspec(dllimport) WCHAR *__stdcall GetCommandLineW(void);
__declspec(dllimport) DWORD __stdcall GetEnvironmentVariableW(
    const WCHAR *lpName, WCHAR *lpBuffer, DWORD nSize
);
__declspec(dllimport) BOOL __stdcall SetEnvironmentVariableW(
    const WCHAR *lpName, const WCHAR *lpValue
);
__declspec(dllimport) DWORD __stdcall GetFullPathNameW(
    const WCHAR *lpFileName, DWORD nBufferLength, WCHAR *lpBuffer, WCHAR **lpFilePart
);
__declspec(dllimport) HANDLE __stdcall CreateFileW(
    const WCHAR *lpFileName,
    DWORD dwDesiredAccess,
    DWORD dwShareMode,
    void *lpSecurityAttributes,
    DWORD dwCreationDisposition,
    DWORD dwFlagsAndAttributes,
    HANDLE hTemplateFile
);
__declspec(dllimport) BOOL __stdcall WaitNamedPipeW(
    const WCHAR *lpNamedPipeName, DWORD nTimeOut
);
__declspec(dllimport) BOOL __stdcall WriteFile(
    HANDLE hFile,
    const void *lpBuffer,
    DWORD nNumberOfBytesToWrite,
    DWORD *lpNumberOfBytesWritten,
    void *lpOverlapped
);
__declspec(dllimport) BOOL __stdcall FlushFileBuffers(HANDLE hFile);
__declspec(dllimport) BOOL __stdcall CloseHandle(HANDLE hObject);
__declspec(dllimport) DWORD __stdcall GetLastError(void);
__declspec(dllimport) int __stdcall WideCharToMultiByte(
    unsigned int CodePage,
    DWORD dwFlags,
    const WCHAR *lpWideCharStr,
    int cchWideChar,
    char *lpMultiByteStr,
    int cbMultiByte,
    const char *lpDefaultChar,
    BOOL *lpUsedDefaultChar
);
__declspec(dllimport) void __stdcall ExitProcess(unsigned int uExitCode);
__declspec(dllimport) BOOL __stdcall AllowSetForegroundWindow(DWORD dwProcessId);
__declspec(dllimport) int __cdecl Py_Main(int argc, WCHAR **argv);

#define BUF_CAP      4096
#define MAX_ARGS     64
#define ARG_POOL_CAP 32768
#define UTF8_CAP     65536

static WCHAR exe_path[BUF_CAP];
static WCHAR dir_path[BUF_CAP];
static WCHAR runpy_path[BUF_CAP];
static WCHAR user_buf[256];
static WCHAR pipe_name[512];
static WCHAR env_buf[32];
static WCHAR full_path_buf[BUF_CAP];
static WCHAR arg_pool[ARG_POOL_CAP];
static WCHAR *user_argv[MAX_ARGS];
static WCHAR *py_argv[MAX_ARGS + 4];
static char utf8_payload[UTF8_CAP];

static WCHAR *append_wstr(WCHAR *dst, const WCHAR *end, const WCHAR *src) {
    while (*src && dst < end) {
        *dst++ = *src++;
    }
    return dst;
}

static BOOL wstr_eq(const WCHAR *a, const WCHAR *b) {
    while (*a && *b) {
        if (*a != *b) {
            return 0;
        }
        ++a;
        ++b;
    }
    return *a == *b;
}

static BOOL wstr_starts_with(const WCHAR *s, const WCHAR *prefix) {
    while (*prefix) {
        if (*s != *prefix) {
            return 0;
        }
        ++s;
        ++prefix;
    }
    return 1;
}

static BOOL is_safe_tag_char(WCHAR ch) {
    return (ch >= L'A' && ch <= L'Z')
        || (ch >= L'a' && ch <= L'z')
        || (ch >= L'0' && ch <= L'9')
        || ch == L'_'
        || ch == L'-';
}

/* Windows CommandLineToArgvW kurallarına uygun argüman ayrıştırıcı (argv[0] atlanır). */
static int parse_user_args(const WCHAR *cmd) {
    if (!cmd || !*cmd) {
        return 0;
    }

    const WCHAR *p = cmd;
    /* argv[0] (exe yolu) atla */
    if (*p == L'"') {
        ++p;
        while (*p && *p != L'"') {
            ++p;
        }
        if (*p == L'"') {
            ++p;
        }
    } else {
        while (*p && *p != L' ' && *p != L'\t') {
            ++p;
        }
    }

    int argc = 0;
    WCHAR *out = arg_pool;
    WCHAR *out_end = arg_pool + ARG_POOL_CAP - 1;

    while (*p && argc < MAX_ARGS) {
        while (*p == L' ' || *p == L'\t') {
            ++p;
        }
        if (!*p) {
            break;
        }
        if (out >= out_end) {
            break;
        }

        user_argv[argc++] = out;
        BOOL in_quotes = 0;

        while (*p) {
            if (*p == L'\\') {
                int bs = 0;
                while (*p == L'\\') {
                    ++bs;
                    ++p;
                }
                if (*p == L'"') {
                    for (int i = 0; i < bs / 2 && out < out_end; ++i) {
                        *out++ = L'\\';
                    }
                    if (bs % 2 == 1) {
                        if (out < out_end) {
                            *out++ = L'"';
                        }
                        ++p;
                    } else {
                        in_quotes = !in_quotes;
                        ++p;
                    }
                } else {
                    for (int i = 0; i < bs && out < out_end; ++i) {
                        *out++ = L'\\';
                    }
                }
            } else if (*p == L'"') {
                if (in_quotes && p[1] == L'"') {
                    if (out < out_end) {
                        *out++ = L'"';
                    }
                    p += 2;
                } else {
                    in_quotes = !in_quotes;
                    ++p;
                }
            } else if (!in_quotes && (*p == L' ' || *p == L'\t')) {
                break;
            } else {
                if (out < out_end) {
                    *out++ = *p;
                }
                ++p;
            }
        }
        if (out < out_end) {
            *out++ = 0;
        } else {
            *out_end = 0;
        }
    }

    return argc;
}

/* Mevcut açık Cebirci PDF örneğine Win32 Named Pipe üzerinden doğrudan yönlendirir. */
static BOOL try_forward_via_pipe(int user_argc) {
    DWORD ulen = GetEnvironmentVariableW(L"USERNAME", user_buf, 255);
    if (ulen == 0 || ulen >= 255) {
        WCHAR *u = append_wstr(user_buf, user_buf + 255, L"user");
        *u = 0;
        ulen = 4;
    } else {
        user_buf[ulen] = 0;
        for (DWORD i = 0; i < ulen; ++i) {
            if (!is_safe_tag_char(user_buf[i])) {
                user_buf[i] = L'_';
            }
        }
    }

    WCHAR *p = append_wstr(pipe_name, pipe_name + 511, L"\\\\.\\pipe\\cebirci-pdf-");
    p = append_wstr(p, pipe_name + 511, user_buf);
    *p = 0;

    HANDLE hPipe = CreateFileW(
        pipe_name,
        GENERIC_READ | GENERIC_WRITE,
        0,
        0,
        OPEN_EXISTING,
        0,
        0
    );
    if (hPipe == INVALID_HANDLE_VALUE && GetLastError() == ERROR_PIPE_BUSY) {
        if (WaitNamedPipeW(pipe_name, 250)) {
            hPipe = CreateFileW(
                pipe_name,
                GENERIC_READ | GENERIC_WRITE,
                0,
                0,
                OPEN_EXISTING,
                0,
                0
            );
        }
    }
    if (hPipe == INVALID_HANDLE_VALUE) {
        return 0;
    }

    DWORD payload_len = 0;
    if (user_argc == 0) {
        const char *act = "__ACTIVATE__";
        while (act[payload_len]) {
            utf8_payload[payload_len] = act[payload_len];
            ++payload_len;
        }
    } else {
        for (int i = 0; i < user_argc; ++i) {
            const WCHAR *arg = user_argv[i];
            if (!arg || !*arg) {
                continue;
            }
            const WCHAR *to_send = arg;
            if (arg[0] != L'-' && !wstr_starts_with(arg, L"file://")) {
                DWORD flen = GetFullPathNameW(arg, BUF_CAP - 1, full_path_buf, 0);
                if (flen > 0 && flen < BUF_CAP - 1) {
                    full_path_buf[flen] = 0;
                    to_send = full_path_buf;
                }
            }
            if (payload_len > 0 && payload_len < UTF8_CAP - 2) {
                utf8_payload[payload_len++] = '\n';
            }
            int avail = (int)(UTF8_CAP - 1 - payload_len);
            if (avail <= 0) {
                break;
            }
            int n = WideCharToMultiByte(
                CP_UTF8, 0, to_send, -1, utf8_payload + payload_len, avail, 0, 0
            );
            if (n > 1) {
                payload_len += (DWORD)(n - 1);
            }
        }
        if (payload_len == 0) {
            const char *act = "__ACTIVATE__";
            while (act[payload_len]) {
                utf8_payload[payload_len] = act[payload_len];
                ++payload_len;
            }
        }
    }

    AllowSetForegroundWindow(ASFW_ANY);
    DWORD written = 0;
    BOOL ok = WriteFile(hPipe, utf8_payload, payload_len, &written, 0);
    if (ok) {
        FlushFileBuffers(hPipe);
    }
    CloseHandle(hPipe);
    return ok && written == payload_len;
}

void entry(void) {
    DWORD len = GetModuleFileNameW(0, exe_path, BUF_CAP - 1);
    if (len == 0 || len >= BUF_CAP - 1) {
        ExitProcess(1);
    }
    exe_path[len] = 0;

    DWORD last_slash = 0;
    for (DWORD i = 0; i < len; ++i) {
        if (exe_path[i] == L'\\' || exe_path[i] == L'/') {
            last_slash = i;
        }
    }
    for (DWORD i = 0; i < last_slash; ++i) {
        dir_path[i] = exe_path[i];
    }
    dir_path[last_slash] = 0;

    WCHAR *rp = append_wstr(runpy_path, runpy_path + BUF_CAP - 1, dir_path);
    rp = append_wstr(rp, runpy_path + BUF_CAP - 1, L"\\run.py");
    *rp = 0;

    int user_argc = parse_user_args(GetCommandLineW());

    /* --self-test-ui veya CEBIRCI_PDF_NO_SINGLE=1 değilse tek örnek IPC dene */
    BOOL skip_ipc = 0;
    for (int i = 0; i < user_argc; ++i) {
        if (wstr_eq(user_argv[i], L"--self-test-ui")) {
            skip_ipc = 1;
            break;
        }
    }
    if (!skip_ipc) {
        DWORD elen = GetEnvironmentVariableW(L"CEBIRCI_PDF_NO_SINGLE", env_buf, 31);
        if (elen == 1 && env_buf[0] == L'1') {
            skip_ipc = 1;
        }
    }

    if (!skip_ipc) {
        if (try_forward_via_pipe(user_argc)) {
            ExitProcess(0);
        }
        SetEnvironmentVariableW(L"CEBIRCI_PDF_IPC_CHECKED", L"1");
    }

    /* Salt-okunur WindowsApps/Program Files içinde .pyc yazma girişimini kapat */
    SetEnvironmentVariableW(L"PYTHONDONTWRITEBYTECODE", L"1");

    int py_argc = 0;
    py_argv[py_argc++] = exe_path;
    py_argv[py_argc++] = (WCHAR *)L"-B";
    py_argv[py_argc++] = runpy_path;
    for (int i = 0; i < user_argc; ++i) {
        py_argv[py_argc++] = user_argv[i];
    }
    py_argv[py_argc] = 0;

    int rc = Py_Main(py_argc, py_argv);
    ExitProcess((unsigned int)rc);
}
