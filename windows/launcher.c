/* Cebirci PDF — Sıfır CRT bağımlı 64-bit Windows GUI başlatıcısı. */

typedef unsigned short WCHAR;
typedef unsigned short WORD;
typedef unsigned int DWORD;
typedef int BOOL;
typedef void *HANDLE;

typedef struct _STARTUPINFOW {
    DWORD cb;
    WCHAR *lpReserved;
    WCHAR *lpDesktop;
    WCHAR *lpTitle;
    DWORD dwX;
    DWORD dwY;
    DWORD dwXSize;
    DWORD dwYSize;
    DWORD dwXCountChars;
    DWORD dwYCountChars;
    DWORD dwFillAttribute;
    DWORD dwFlags;
    WORD wShowWindow;
    WORD cbReserved2;
    unsigned char *lpReserved2;
    HANDLE hStdInput;
    HANDLE hStdOutput;
    HANDLE hStdError;
} STARTUPINFOW;

typedef struct _PROCESS_INFORMATION {
    HANDLE hProcess;
    HANDLE hThread;
    DWORD dwProcessId;
    DWORD dwThreadId;
} PROCESS_INFORMATION;

__declspec(dllimport) DWORD __stdcall GetModuleFileNameW(
    HANDLE hModule, WCHAR *lpFilename, DWORD nSize
);
__declspec(dllimport) WCHAR *__stdcall GetCommandLineW(void);
__declspec(dllimport) BOOL __stdcall CreateProcessW(
    const WCHAR *lpApplicationName,
    WCHAR *lpCommandLine,
    void *lpProcessAttributes,
    void *lpThreadAttributes,
    BOOL bInheritHandles,
    DWORD dwCreationFlags,
    void *lpEnvironment,
    const WCHAR *lpCurrentDirectory,
    STARTUPINFOW *lpStartupInfo,
    PROCESS_INFORMATION *lpProcessInformation
);
__declspec(dllimport) BOOL __stdcall CloseHandle(HANDLE hObject);
__declspec(dllimport) void __stdcall ExitProcess(unsigned int uExitCode);
__declspec(dllimport) int __stdcall MessageBoxW(
    HANDLE hWnd, const WCHAR *lpText, const WCHAR *lpCaption, unsigned int uType
);

#define BUF_CAP 4096
#define CMD_CAP 32768

static WCHAR exe_path[BUF_CAP];
static WCHAR dir_path[BUF_CAP];
static WCHAR pythonw_path[BUF_CAP];
static WCHAR runpy_path[BUF_CAP];
static WCHAR cmd_line[CMD_CAP];
static STARTUPINFOW si;
static PROCESS_INFORMATION pi;

static WCHAR *append_str(WCHAR *dst, const WCHAR *end, const WCHAR *src) {
    while (*src && dst < end) {
        *dst++ = *src++;
    }
    return dst;
}

static WCHAR *append_quoted(WCHAR *dst, const WCHAR *end, const WCHAR *src) {
    if (dst < end) {
        *dst++ = L'"';
    }
    dst = append_str(dst, end, src);
    if (dst < end) {
        *dst++ = L'"';
    }
    return dst;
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

    WCHAR *p = append_str(pythonw_path, pythonw_path + BUF_CAP - 1, dir_path);
    p = append_str(p, pythonw_path + BUF_CAP - 1, L"\\pythonw.exe");
    *p = 0;

    p = append_str(runpy_path, runpy_path + BUF_CAP - 1, dir_path);
    p = append_str(p, runpy_path + BUF_CAP - 1, L"\\run.py");
    *p = 0;

    const WCHAR *raw_cmd = GetCommandLineW();
    const WCHAR *rest = raw_cmd;
    if (rest && *rest) {
        if (*rest == L'"') {
            ++rest;
            while (*rest && *rest != L'"') {
                ++rest;
            }
            if (*rest == L'"') {
                ++rest;
            }
        } else {
            while (*rest && *rest != L' ' && *rest != L'\t') {
                ++rest;
            }
        }
        while (*rest == L' ' || *rest == L'\t') {
            ++rest;
        }
    }

    WCHAR *cmd_end = cmd_line + CMD_CAP - 1;
    WCHAR *c = append_quoted(cmd_line, cmd_end, pythonw_path);
    c = append_str(c, cmd_end, L" ");
    c = append_quoted(c, cmd_end, runpy_path);
    if (rest && *rest) {
        c = append_str(c, cmd_end, L" ");
        c = append_str(c, cmd_end, rest);
    }
    *c = 0;

    si.cb = (DWORD)sizeof(si);
    if (!CreateProcessW(pythonw_path, cmd_line, 0, 0, 0, 0, 0, 0, &si, &pi)) {
        MessageBoxW(
            0,
            L"Cebirci PDF ba\u015flat\u0131lamad\u0131 (pythonw.exe bulunamad\u0131 veya \u00e7al\u0131\u015ft\u0131r\u0131lamad\u0131).",
            L"Cebirci PDF",
            0x00000010U
        );
        ExitProcess(1);
    }

    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    ExitProcess(0);
}
