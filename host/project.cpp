// The project owns the entry point, not a second runtime or version resolver.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string>

static int failure(bool hidden, const wchar_t *message)
{
    if (!hidden) {
        MessageBoxW(nullptr, message, L"CoRig", MB_ICONERROR);
    } else {
        char bytes[1024];
        int n = WideCharToMultiByte(CP_UTF8, 0, message, -1, bytes, sizeof(bytes), nullptr, nullptr);
        DWORD written{};
        if (n > 1) WriteFile(GetStdHandle(STD_ERROR_HANDLE), bytes, n - 1, &written, nullptr);
    }
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR args, int)
{
    const bool hidden = wcscmp(args, L"--hidden") == 0;
    if (*args && !hidden) return failure(true, L"Expected no arguments or --hidden.");
    // The only machine-specific value is the stable tool entry, never the original project path.
    auto resource = FindResourceW(instance, MAKEINTRESOURCEW(1), RT_RCDATA);
    auto host = resource ? static_cast<const wchar_t *>(LockResource(LoadResource(instance, resource))) : nullptr;
    const DWORD size = resource ? SizeofResource(instance, resource) : 0;
    if (!host || size < 4 || size % 2 || host[size / 2 - 1])
        return failure(hidden, L"工程入口损坏，请用 CoRig 重新生成。Invalid project launcher.");
    wchar_t path[32768];
    DWORD length = GetModuleFileNameW(nullptr, path, 32768);
    if (!length || length >= 32768) return failure(hidden, L"无法定位工程。Cannot locate project.");
    std::wstring folder(path, length);
    folder.resize(folder.find_last_of(L"\\") + 1);
    // Pass a directory without a trailing backslash before the closing quote. No shell or PATH lookup.
    std::wstring command = L"\"" + std::wstring(host) + L"\" run \"" + folder + L".\"";
    if (hidden) command += L" --hidden";
    STARTUPINFOW si{sizeof(si)};
    if (hidden) {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    PROCESS_INFORMATION child{};
    if (!CreateProcessW(host, command.data(), nullptr, nullptr, hidden, CREATE_NO_WINDOW, nullptr,
                        folder.c_str(), &si, &child))
        return failure(hidden, L"请安装或修复本机 CoRig，并重新生成工程入口。Install or repair CoRig.");
    CloseHandle(child.hThread);
    DWORD status = 1;
    if (WaitForSingleObject(child.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess, &status);
    CloseHandle(child.hProcess);
    if (status && !hidden)
        return failure(false, L"启动失败。请检查工程文件和依赖，安装或修复工程要求的 CoRig 版本。\n"
                              L"在工程目录运行 corig run . 查看具体错误。Check the required CoRig runtime.");
    return static_cast<int>(status);
}
