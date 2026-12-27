/* Startprogramm: laedt Python aus dem Programmordner und startet Retouchinator. GUI und Konsole aus derselben Quelle. */
#include <windows.h>
#include <shellapi.h>
#include <stdlib.h>
#include <wchar.h>
typedef int (*PyMain)(int, wchar_t **);
int main(void) {
    static wchar_t dir[32768], dll[32768 + 32], run[32768 + 32]; int n, i;
    GetModuleFileNameW(NULL, dir, 32767); wchar_t *p = wcsrchr(dir, L'\\'); if (p) *p = 0;
    SetDllDirectoryW(dir); wcscpy(dll, dir); wcscat(dll, L"\\python313.dll"); wcscpy(run, dir); wcscat(run, L"\\app\\run.py");
    HMODULE h = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH); PyMain f = h ? (PyMain)(void *)GetProcAddress(h, "Py_Main") : NULL;
    if (!f) { MessageBoxW(NULL, L"Retouchinator ist unvollst\u00e4ndig installiert. Bitte neu installieren.\n\nThe installation is incomplete. Please reinstall.", L"Retouchinator", MB_ICONERROR); return 1; }
    wchar_t **a = CommandLineToArgvW(GetCommandLineW(), &n), **b = calloc(n + 2, sizeof(*b)); static wchar_t exe[32768]; GetModuleFileNameW(NULL, exe, 32767); b[0] = exe; b[1] = run;
    for (i = 1; i < n; i++) b[i + 1] = a[i];
    return f(n + 1, b);
}
int WINAPI WinMain(HINSTANCE a, HINSTANCE b, LPSTR c, int d) { (void)a; (void)b; (void)c; (void)d; return main(); }
