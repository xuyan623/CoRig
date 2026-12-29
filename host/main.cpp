// Native Windows entry, child lifetime and WebView surface for one application.
#include <windows.h>
#include <cstdlib>
#include <dwmapi.h>
#include <shlwapi.h>
#include <shobjidl.h>
#include <wrl.h>
#include <WebView2.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <algorithm>
#include <memory>
#include <map>
#include <sstream>

#include "image.hpp"
#include "window_fit.hpp"
using namespace Microsoft::WRL;
using namespace std;
namespace fs = std::filesystem;
using Handle = unique_ptr<void, decltype(&CloseHandle)>;
constexpr UINT tick = 1;
constexpr DWORD frameBufferBytes = 256 * 1024;
constexpr UINT failed = WM_APP + 1;

// Python owns resource state. The host only handles renderer messages and PNG data.
struct Surface
{
    HWND window{};
    Surface *owner = nullptr;
    map<string, unique_ptr<Surface>> children;
    Handle output{nullptr, CloseHandle}, input{nullptr, CloseHandle};
    ComPtr<ICoreWebView2Controller> controller;
    ComPtr<ICoreWebView2> web;
    ComPtr<ICoreWebView2Environment12> environment;
    map<unsigned, ComPtr<ICoreWebView2SharedBuffer>> streams;
    HANDLE worker{}; // Owned by launch for the lifetime of every surface.
    string pending, surfaceName = "dashboard";
    fs::path pagePath, themeScript;
    bool hidden = false;
    int minWidth = 0, minHeight = 0, showMode = SW_SHOWNORMAL;
    bool closing = false;
    unsigned showCount = 0;
    unsigned activations = 0;

    void send(const string &bytes)
    {
        if (owner) {
            owner->send(bytes);
            return;
        }
        DWORD sent{};
        if (!WriteFile(input.get(), bytes.data(), static_cast<DWORD>(bytes.size()), &sent, nullptr) ||
            sent != bytes.size())
            PostMessage(window, failed, 0, 0);
    }

    void resize()
    {
        RECT area{};
        if (controller && !IsIconic(window) && GetClientRect(window, &area))
            controller->put_Bounds(area);
    }

    // Capture the browser's own composited surface without restoring its parent.
    CaptureOptions captureRequest(const string &line) const
    {
        CaptureOptions opts;
        istringstream values(line.substr(7));
        values>>opts.width>>opts.x>>opts.y>>opts.w>>opts.h>>opts.jpeg;
        int cx,cy;
        while(hidden && values>>cx>>cy) opts.probes.emplace_back(cx,cy);
        return opts;
    }

    void capture(CaptureOptions opts)
    {
        ComPtr<IStream> stream;
        if (FAILED(CreateStreamOnHGlobal(nullptr, TRUE, &stream)))
        {
            send("error stream\n");
            return;
        }
        auto cb =
            Callback<ICoreWebView2CapturePreviewCompletedHandler>([this, stream, opts](HRESULT hr) -> HRESULT {
                STATSTG info{};
                HGLOBAL data{};
                if (FAILED(hr) || FAILED(stream->Stat(&info, STATFLAG_NONAME)) || !info.cbSize.QuadPart ||
                    info.cbSize.QuadPart > 32 * 1024 * 1024 ||
                    FAILED(GetHGlobalFromStream(stream.Get(), &data)))
                {
                    send("error capture\n");
                    return S_OK;
                }
                if(!opts.probes.empty()) {
                    try { send("probe "+opts.transform(stream.Get())+"\n"); }
                    catch(const exception&) { send("error probe\n"); }
                    return S_OK;
                }
                if(opts.width||opts.w) {
                    try {
                        auto dataBytes=opts.transform(stream.Get());
                        send("png "+to_string(dataBytes.size())+"\n");
                        send(dataBytes);
                    } catch(const exception&) { send("error image conversion\n"); }
                    return S_OK;
                }
                auto ptr = static_cast<const char *>(GlobalLock(data));
                if (!ptr)
                {
                    send("error memory\n");
                    return S_OK;
                }
                string png(ptr, info.cbSize.LowPart);
                GlobalUnlock(data);
                send("png " + to_string(png.size()) + "\n");
                send(png);
                return S_OK;
            });
        if (FAILED(
                web->CapturePreview(opts.jpeg?COREWEBVIEW2_CAPTURE_PREVIEW_IMAGE_FORMAT_JPEG:COREWEBVIEW2_CAPTURE_PREVIEW_IMAGE_FORMAT_PNG, stream.Get(), cb.Get())))
            send("error preview\n");
    }

    HRESULT attach(ICoreWebView2Controller *value)
    {
        controller = value;
        // Match the initial compositor surface to the dashboard before its first frame.
        ComPtr<ICoreWebView2Controller2> colors;
        if (SUCCEEDED(controller.As(&colors)))
            colors->put_DefaultBackgroundColor(COREWEBVIEW2_COLOR{255, 16, 25, 35});
        // The renderer must produce frames even when its parent HWND has never been shown.
        if (FAILED(controller->put_IsVisible(TRUE)))
            return E_FAIL;
        resize();
        if (FAILED(controller->get_CoreWebView2(&web)))
            return E_FAIL;
        EventRegistrationToken token{};
        auto messages = Callback<ICoreWebView2WebMessageReceivedEventHandler>(
            [this](ICoreWebView2 *, ICoreWebView2WebMessageReceivedEventArgs *args) -> HRESULT {
                LPWSTR raw{};
                if (FAILED(args->TryGetWebMessageAsString(&raw)))
                    return S_OK;
                wstring message(raw);
                CoTaskMemFree(raw);
                if (message == L"ready" || message == L"painted" ||
                    (message.starts_with(L"action ") && message.find_first_of(L"\r\n") == wstring::npos))
                {
                    string record;
                    for (wchar_t ch : message)
                    {
                        if (ch > 127)
                            return S_OK;
                        record.push_back(static_cast<char>(ch));
                    }
                    send(record + "\n");
                }
                return S_OK;
            });
        if (FAILED(web->add_WebMessageReceived(messages.Get(), &token)))
            return E_FAIL;
        ifstream page(pagePath, ios::binary);
        string html((istreambuf_iterator<char>(page)), {});
        if (html.empty())
            return E_FAIL;
        // Install before page listeners, so theme messages never become data frames.
        ifstream shared(themeScript, ios::binary);
        string theme((istreambuf_iterator<char>(shared)), {});
        if (theme.empty()) return E_FAIL;
        theme = "window.rigWindow='" + surfaceName + "';\n" + theme;
        // The view library is only needed by composite dashboards.
        if (pagePath.filename() == L"controls.html") {
            for (auto module : {"instruments.js","layout.js","panels.js","tables.js","inspection.js","controls.js","collections.js","sync.js"}) {
                ifstream library(themeScript.parent_path() / module, ios::binary);
                if (!library) return E_FAIL;
                theme += "\n;\n" + string((istreambuf_iterator<char>(library)), {});
            }
            // Initial window fitting measures the real DOM, without editing the UI modules.
            theme += "\n;\n";
            theme += windowFitScript;
        }
        auto at = html.find("<script");
        if (at != string::npos)
            html.insert(at, "<script>" + theme + "</script>");
        int n = MultiByteToWideChar(CP_UTF8, 0, html.c_str(), -1, nullptr, 0);
        wstring content(n, 0);
        MultiByteToWideChar(CP_UTF8, 0, html.c_str(), -1, content.data(), n);
        return web->NavigateToString(content.c_str());
    }

    void start(const wstring &profile)
    {
        LPWSTR version{};
        const auto available = GetAvailableCoreWebView2BrowserVersionString(nullptr, &version);
        CoTaskMemFree(version);
        if (FAILED(available))
        {
            const char error[] = "Microsoft Edge WebView2 Runtime is required for this view.\n";
            DWORD written{};
            WriteFile(GetStdHandle(STD_ERROR_HANDLE), error, sizeof(error) - 1, &written, nullptr);
            PostMessage(window, failed, 0, 0);
            return;
        }
        auto env = Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
            [this](HRESULT hr, ICoreWebView2Environment *browser) -> HRESULT {
                if (browser) browser->QueryInterface(IID_PPV_ARGS(&environment));
                auto cb = Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                    [this](HRESULT status, ICoreWebView2Controller *view) -> HRESULT {
                        if (FAILED(status) || !view || FAILED(attach(view)))
                            PostMessage(window, failed, 0, 0);
                        return S_OK;
                    });
                if (FAILED(hr) || !browser ||
                    FAILED(browser->CreateCoreWebView2Controller(window, cb.Get())))
                    PostMessage(window, failed, 0, 0);
                return S_OK;
            });
        // Repeated readbacks of an occluded GPU surface can stall for seconds.
        // Isolate the hidden compositor so it never changes an interactive profile.
        auto folder=fs::path(profile);
        static const bool offscreen=hidden && !GetEnvironmentVariableW(L"CORIG_SYSTEM_COMPOSITOR",nullptr,0) &&
           !GetEnvironmentVariableW(L"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",nullptr,0);
        if(offscreen) {
            folder/=L"offscreen";
            SetEnvironmentVariableW(L"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",L"--disable-gpu-compositing");
        }
        if (FAILED(CreateCoreWebView2EnvironmentWithOptions(nullptr, folder.c_str(), nullptr, env.Get())))
            PostMessage(window, failed, 0, 0);
    }

    // Commands are ASCII records. Web payloads use percent-encoded UTF-8 fields.
    // A child surface larger than the hidden HWND can retain the old compositor clip.
    bool viewport(int width, int height)
    {
        if (width < 320 || width > 4096 || height < 200 || height > 2400) return false;
        const int dpi = GetDpiForWindow(window);
        RECT area{0,0,MulDiv(width,dpi,96),MulDiv(height,dpi,96)};
        RECT outer=area;
        if (!AdjustWindowRectExForDpi(&outer,GetWindowLongW(window,GWL_STYLE),FALSE,
                                      GetWindowLongW(window,GWL_EXSTYLE),dpi)) return false;
        if (!SetWindowPos(window,nullptr,0,0,outer.right-outer.left,outer.bottom-outer.top,
                          SWP_NOMOVE|SWP_NOACTIVATE|SWP_NOZORDER)) return false;
        RECT client{}, actual{};
        if (!GetClientRect(window,&client) || !EqualRect(&client,&area)) return false;
        return SUCCEEDED(controller->put_Bounds(area)) &&
               SUCCEEDED(controller->get_Bounds(&actual)) && EqualRect(&area, &actual);

    }

    void createChild(const string &line)
    {
        istringstream args(line.substr(7));
        string name;
        int width, height;
        if (!(args >> name >> width >> height) || children.contains(name)) {
            send("error window\n");
            return;
        }
        auto child = make_unique<Surface>();
        child->hidden = hidden;
        child->owner = this;
        if (name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_") != string::npos) {
            send("error window name\n");
            return;
        }
        child->surfaceName = name;
        child->worker = worker;
        child->themeScript = themeScript;
        int dpi = GetDpiForWindow(window);
        child->window = CreateWindow(L"CoRigSurface", L"CoRig", WS_OVERLAPPEDWINDOW,
                                     CW_USEDEFAULT, CW_USEDEFAULT,
                                     MulDiv(width,dpi,96), MulDiv(height,dpi,96),
                                     nullptr, nullptr, GetModuleHandle(nullptr), nullptr);
        if (!child->window) {
            send("error window\n");
            return;
        }
        SetWindowLongPtr(child->window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(child.get()));
        children.emplace(name, std::move(child));
        send("created\n");
    }

    void dispatch(const string &line)
    {
        if (line == "keep-open" && !owner) {
            closing = false;
            return;
        }
        if (line == "detach" && !owner) {
            PostQuitMessage(0);
            return;
        }
        // Share a private mapping with the worker. JavaScript receives read-only access
        // and a numeric subscription id, never a process handle or mapping name.
        if (line.starts_with("stream "))
        {
            istringstream args(line.substr(7));
            unsigned id, bytes;
            ComPtr<ICoreWebView2SharedBuffer> buffer;
            ComPtr<ICoreWebView2_17> target;
            HANDLE mapping{}, remote{};
            if (!(args >> id >> bytes) || bytes < 32 || bytes > 64 * 1024 * 1024 ||
                streams.contains(id) || !environment || FAILED(web.As(&target)) ||
                FAILED(environment->CreateSharedBuffer(bytes, &buffer)) ||
                FAILED(buffer->get_FileMappingHandle(&mapping)) ||
                FAILED(target->PostSharedBufferToScript(buffer.Get(),
                    COREWEBVIEW2_SHARED_BUFFER_ACCESS_READ_ONLY, to_wstring(id).c_str())) ||
                !DuplicateHandle(GetCurrentProcess(), mapping, worker, &remote,
                                 FILE_MAP_WRITE | FILE_MAP_READ, FALSE, 0))
            {
                send("error WebView2 shared buffer unavailable\n");
                return;
            }
            streams.emplace(id, buffer);
            send("mapped " + to_string(reinterpret_cast<uintptr_t>(remote)) + "\n");
            return;
        }
        // Secondary views have independent WebViews and share the serialized Python session.
        if (line.starts_with("window ") && !owner)
            createChild(line);
        else if (line.starts_with("to ") && !owner)
        {
            auto end = line.find(' ',3);
            auto child = children.find(line.substr(3,end-3));
            if (child == children.end() || end == string::npos)
                send("error view\n");
            else child->second->dispatch(line.substr(end+1));
        }
        else if (line.starts_with("init "))
        {
            // The trusted Python view supplies its own HTML entry, independent of the host.
            pagePath = fs::path(std::u8string(line.begin() + 5, line.end()));
            wchar_t profile[32768]{};
            GetEnvironmentVariable(L"CORIG_PROFILE", profile, 32768);
            start(profile);
        }
        else if (line == "state")
        {
            send("state " + to_string(reinterpret_cast<uintptr_t>(window)) + " " +
                 to_string(IsWindowVisible(window)) + " " + to_string(IsIconic(window)) + " " +
                 to_string(showCount) + " " + to_string(activations) + "\n");
        }
        // Size only hidden review surfaces, in CSS pixels. Never resize the user's window.
        else if (line.starts_with("viewport ") && hidden && controller)
        {
            int width{}, height{};
            istringstream dimensions(line.substr(9));
            dimensions >> width >> height;
            if (!dimensions || !viewport(width,height))
                send("error viewport\n");
            else
                send("viewport\n");
        }
        // Initial placement precedes saved bounds. Never mutate a hidden review surface.
        else if (line.starts_with("natural ") && !hidden && !IsWindowVisible(window))
        {
            // Auto-sized windows: only set native limits; content decides the first size.
            int width{}, height{};
            istringstream args(line.substr(8));
            if (!(args >> width >> height) || width < 1 || height < 1 || width > 16384 || height > 16384)
                send("error natural\n");
            else
            {
                minWidth = width;
                minHeight = height;
                showMode = SW_SHOWNORMAL;
                send("natural\n");
            }
        }
        // Hidden probes let content settle at a candidate CSS client size before showing.
        else if (line.starts_with("probe ") && !hidden && !IsWindowVisible(window) && controller)
        {
            int width{}, height{};
            istringstream args(line.substr(6));
            if (!(args >> width >> height) || width < 1 || height < 1 || width > 4096 || height > 2400 ||
                !viewport(width, height))
                send("error probe\n");
            else
                send("probed\n");
        }
        else if (line == "measure" && !hidden && web)
        {
            auto done = Callback<ICoreWebView2ExecuteScriptCompletedHandler>(
                [this](HRESULT result, LPCWSTR json) -> HRESULT {
                    string value;
                    if (SUCCEEDED(result) && json) {
                        // The worker reads its control pipe as ASCII lines; keep JSON
                        // valid by spelling non-ASCII UTF-16 units as \uXXXX escapes.
                        for (const wchar_t *p = json; *p; ++p) {
                            if (*p < 128) {
                                value.push_back(static_cast<char>(*p));
                            } else {
                                char escaped[7]{};
                                snprintf(escaped, sizeof(escaped), "\\u%04x", static_cast<unsigned>(*p) & 0xffff);
                                value += escaped;
                            }
                        }
                    }
                    if (value.empty() || value == "null")
                        send("error measure\n");
                    else
                        send("measured " + value + "\n");
                    return S_OK;
                });
            if (FAILED(web->ExecuteScript(L"window.rigWindowFit?window.rigWindowFit():null", done.Get())))
                send("error measure\n");
        }
        else if (line.starts_with("fit ") && !hidden && !IsWindowVisible(window))
        {
            // Apply a chosen CSS client area, clamped to this monitor's work area at its DPI.
            int cssWidth{}, cssHeight{};
            istringstream args(line.substr(4));
            if (!(args >> cssWidth >> cssHeight) || cssWidth < 1 || cssHeight < 1 || cssWidth > 16384 || cssHeight > 16384)
                send("error fit\n");
            else
            {
                MONITORINFO info{sizeof(MONITORINFO)};
                GetMonitorInfo(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &info);
                const RECT work = info.rcWork;
                const int dpi = GetDpiForWindow(window);
                RECT area{0, 0, MulDiv(cssWidth, dpi, 96), MulDiv(cssHeight, dpi, 96)};
                RECT outer = area;
                if (!AdjustWindowRectExForDpi(&outer, GetWindowLongW(window, GWL_STYLE), FALSE,
                                              GetWindowLongW(window, GWL_EXSTYLE), dpi))
                    send("error fit\n");
                else
                {
                    const int workWidth = work.right - work.left, workHeight = work.bottom - work.top;
                    const int outerWidth = min<int>(workWidth, outer.right - outer.left);
                    const int outerHeight = min<int>(workHeight, outer.bottom - outer.top);
                    const int x = work.left + (workWidth - outerWidth) / 2;
                    const int y = work.top + (workHeight - outerHeight) / 2;
                    if (!SetWindowPos(window, nullptr, x, y, outerWidth, outerHeight,
                                      SWP_NOACTIVATE | SWP_NOZORDER | SWP_FRAMECHANGED))
                        send("error fit\n");
                    else
                    {
                        resize();
                        RECT client{};
                        GetClientRect(window, &client);
                        const int actualWidth = MulDiv(client.right - client.left, 96, dpi);
                        const int actualHeight = MulDiv(client.bottom - client.top, 96, dpi);
                        send("fitted " + to_string(actualWidth) + " " + to_string(actualHeight) + " " +
                             to_string(dpi) + " " + to_string(workWidth) + " " + to_string(workHeight) + "\n");
                    }
                }
            }
        }
        else if (line.starts_with("bounds ") && !hidden && !IsWindowVisible(window))
        {
            int width{}, height{}, maximize{}, fullscreen{};
            istringstream args(line.substr(7));
            args >> width >> height >> minWidth >> minHeight >> maximize >> fullscreen;
            MONITORINFO info{sizeof(MONITORINFO)};
            GetMonitorInfo(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &info);
            const RECT area = fullscreen ? info.rcMonitor : info.rcWork;
            const int dpi = GetDpiForWindow(window);
            const int w = fullscreen ? area.right-area.left : min<int>(area.right-area.left, MulDiv(width,dpi,96));
            const int h = fullscreen ? area.bottom-area.top : min<int>(area.bottom-area.top, MulDiv(height,dpi,96));
            if (fullscreen)
                SetWindowLongPtr(window, GWL_STYLE, WS_POPUP | WS_SYSMENU);
            showMode = maximize && !fullscreen ? SW_SHOWMAXIMIZED : SW_SHOWNORMAL;
            SetWindowPos(window,nullptr,(area.left+area.right-w)/2,(area.top+area.bottom-h)/2,w,h,
                         SWP_NOACTIVATE | SWP_NOZORDER | SWP_FRAMECHANGED);
            send("configured\n");
        }
        else if (line.starts_with("capture") && web) {
            capture(captureRequest(line));
        }
        // Auxiliary windows retain their WebView and shared device state when hidden.
        else if (line == "hide" && owner)
            ShowWindow(window, SW_HIDE);
        else if (line == "show" && !hidden && !closing)
            ShowWindow(window, showMode);
        else if (line.starts_with("palette ") && web)
        {
            const BOOL dark = line.starts_with("palette mode=dark");
            DwmSetWindowAttribute(window, DWMWA_USE_IMMERSIVE_DARK_MODE, &dark, sizeof(dark));
            if (FAILED(web->PostWebMessageAsString(wstring(line.begin(), line.end()).c_str())))
                send("error palette\n");
        }
        else if (line.starts_with("frame ") && web)
        {
            if (FAILED(web->PostWebMessageAsString(wstring(line.begin() + 6, line.end()).c_str())))
                send("error render\n");
        }
        else if (line.starts_with("title "))
        {
            string title = line.substr(6);
            wstring wide(title.size() + 1, 0);
            MultiByteToWideChar(CP_UTF8, 0, title.c_str(), -1, wide.data(), static_cast<int>(wide.size()));
            SetWindowText(window, wide.c_str());
        }
    }

    void pump()
    {
        DWORD count{};
        if (!PeekNamedPipe(output.get(), nullptr, 0, nullptr, &count, nullptr) || !count)
            return;
        // A dashboard can send a full sample window in one pipe write.
        // Drain the available bytes together instead of waiting a timer tick per 4 KiB.
        string buffer(min(count, frameBufferBytes), '\0');
        if (!ReadFile(output.get(), buffer.data(), static_cast<DWORD>(buffer.size()), &count, nullptr))
            return;
        pending.append(buffer.data(), count);
        for (auto end = pending.find('\n'); end != string::npos; end = pending.find('\n'))
        {
            auto line = pending.substr(0, end);
            pending.erase(0, end + 1);
            dispatch(line);
        }
    }
};

static LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM w, LPARAM l)
{
    auto surface = reinterpret_cast<Surface *>(GetWindowLongPtr(window, GWLP_USERDATA));
    if (surface)
        switch (message)
        {
        case WM_ACTIVATE:
            if (LOWORD(w) != WA_INACTIVE)
                ++surface->activations;
            break;
        case WM_SHOWWINDOW:
            if (w)
                ++surface->showCount;
            break;
        case WM_GETMINMAXINFO:
            if (surface->hidden)
            {
                // The offline viewport can exceed the monitor. Avoid an intermediate
                // screen-clamped resize that leaves child renderers at the wrong size.
                auto bounds = reinterpret_cast<MINMAXINFO *>(l);
                bounds->ptMaxTrackSize = {32767,32767};
                bounds->ptMinTrackSize = {1,1};
                return 0;
            }
            if (surface->minWidth)
            {
                auto bounds = reinterpret_cast<MINMAXINFO *>(l);
                MONITORINFO info{sizeof(MONITORINFO)};
                GetMonitorInfo(MonitorFromWindow(window,MONITOR_DEFAULTTONEAREST),&info);
                const int dpi = GetDpiForWindow(window);
                bounds->ptMinTrackSize = {min<LONG>(info.rcWork.right-info.rcWork.left,MulDiv(surface->minWidth,dpi,96)),
                                          min<LONG>(info.rcWork.bottom-info.rcWork.top,MulDiv(surface->minHeight,dpi,96))};
                return 0;
            }
            break;
        case WM_DPICHANGED:
            if (!surface->hidden)
            {
                const auto r = reinterpret_cast<RECT *>(l);
                SetWindowPos(window,nullptr,r->left,r->top,r->right-r->left,r->bottom-r->top,SWP_NOZORDER|SWP_NOACTIVATE);
            }
            return 0;
        case WM_SIZE:
            surface->resize();
            return 0;
        case WM_APP+42:
            surface->pump();
            return 0;
        case WM_TIMER:
            if (w == tick)
                surface->pump();
            else
                PostQuitMessage(1);
            return 0;
        case WM_CLOSE:
            if (surface->owner) {
                ShowWindow(window, SW_HIDE);
                return 0;
            }
            if (!surface->closing)
            {
                surface->closing = true;
                // The worker decides whether it is safe to stop. Its process handle
                // already ends our message loop on exit, including a worker crash.
                surface->send("request-close\n");
            }
            return 0;
        case failed:
            PostQuitMessage(1);
            return 0;
        }
    return DefWindowProc(window, message, w, l);
}

// Windows argument quoting, including literal quotes and trailing backslashes.
static wstring quote(const wstring &arg)
{
    wstring result = L"\"";
    size_t slashes = 0;
    for (auto ch : arg)
    {
        if (ch == L'\\')
        {
            ++slashes;
            continue;
        }
        result.append(ch == L'"' ? slashes * 2 + 1 : slashes, L'\\');
        slashes = 0;
        result += ch;
    }
    return result.append(slashes * 2, L'\\') + L'"';
}

static int runSurface(HINSTANCE instance, bool hidden, Surface &surface)
{
    // Group developer windows by project and keep the packaged EXE's own identity.
    wchar_t appId[129]{}, iconPath[32768]{};
    const DWORD length = GetEnvironmentVariable(L"CORIG_GROUP", appId, 129);
    if (length && length < 129)
        SetCurrentProcessExplicitAppUserModelID(appId);
    const DWORD size = GetEnvironmentVariable(L"CORIG_ICON", iconPath, 32768);
    auto icon = [&](int metric) {
        const int pixels = GetSystemMetrics(metric);
        HICON result = nullptr;
        if (size && size < 32768)
            result = static_cast<HICON>(LoadImage(nullptr, iconPath, IMAGE_ICON, pixels, pixels, LR_LOADFROMFILE));
        return result ? result : static_cast<HICON>(
            LoadImage(instance, MAKEINTRESOURCE(1), IMAGE_ICON, pixels, pixels, LR_SHARED));
    };
    WNDCLASSEX wc{};
    wc.cbSize = sizeof(wc);
    wc.hInstance = instance;
    wc.lpfnWndProc = procedure;
    wc.lpszClassName = L"CoRigSurface";
    wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
    wc.hIcon = icon(SM_CXICON);
    wc.hIconSm = icon(SM_CXSMICON);
    if (!RegisterClassEx(&wc))
        return 1;
    surface.hidden = hidden;
    // Size in logical pixels so the initial dashboard also fits on high-DPI displays.
    RECT work{};
    if (!SystemParametersInfo(SPI_GETWORKAREA, 0, &work, 0))
        return 1;
    const int dpi = GetDpiForSystem();
    const int width = min<int>(MulDiv(1024, dpi, 96), work.right - work.left);
    const int height = min<int>(MulDiv(660, dpi, 96), work.bottom - work.top);
    surface.window = CreateWindow(wc.lpszClassName, L"CoRig", WS_OVERLAPPEDWINDOW,
                                  (work.left + work.right - width) / 2,
                                  (work.top + work.bottom - height) / 2,
                                  width, height, nullptr, nullptr, instance, nullptr);
    if (!surface.window)
        return 1;
    const BOOL dark = TRUE;
    DwmSetWindowAttribute(surface.window, DWMWA_USE_IMMERSIVE_DARK_MODE, &dark, sizeof(dark));
    SetWindowLongPtr(surface.window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&surface));
    SetTimer(surface.window, tick, 16, nullptr);
    int result = 0;
    bool running = true;
    while (running && MsgWaitForMultipleObjects(1, &surface.worker, FALSE, INFINITE, QS_ALLINPUT) ==
           WAIT_OBJECT_0 + 1)
    {
        MSG msg{};
        while (PeekMessage(&msg, nullptr, 0, 0, PM_REMOVE))
        {
            if (msg.message == WM_QUIT) {
                result = int(msg.wParam);
                running = false;
                break;
            }
            TranslateMessage(&msg);
            DispatchMessage(&msg);
        }
    }
    for (auto &[name, child] : surface.children) {
        if (child->controller) child->controller->Close();
        DestroyWindow(child->window);
    }
    if (surface.controller)
        surface.controller->Close();
    DestroyWindow(surface.window);
    return result;
}

// The runtime passes a restricted, inherited handle to itself. No PID lookup,
// named rendezvous, or user-accessible connection to an existing device worker.
static int attachSurface(HINSTANCE instance, const fs::path &root, const wchar_t *mode, const wchar_t *handle)
{
    if (wstring(mode) != L"hidden" && wstring(mode) != L"desktop") return 1;
    wchar_t *end{};
    auto raw = wcstoull(handle, &end, 10);
    if (!raw || *end) return 1;
    Handle parent(reinterpret_cast<HANDLE>(raw), CloseHandle);
    if (WaitForSingleObject(parent.get(), 0) != WAIT_TIMEOUT) return 1;
    Surface surface;
    surface.worker = parent.get();
    surface.themeScript = root / "web/theme.js";
    surface.output.reset(GetStdHandle(STD_INPUT_HANDLE));
    surface.input.reset(GetStdHandle(STD_OUTPUT_HANDLE));
    for (HANDLE pipe : {surface.output.get(), surface.input.get()})
        if (GetFileType(pipe) != FILE_TYPE_PIPE || !SetHandleInformation(pipe, HANDLE_FLAG_INHERIT, 0)) return 1;
    if (!SetHandleInformation(parent.get(), HANDLE_FLAG_INHERIT, 0)) return 1;
    return runSurface(instance, wstring(mode) == L"hidden", surface);
}

static int launch(HINSTANCE instance, bool host, bool hidden, const fs::path &python, const fs::path &root, wstring command)
{
    STARTUPINFO si{sizeof(si)};
    PROCESS_INFORMATION pi{};
    Surface surface;
    surface.themeScript = root / "web/theme.js";
    Handle reader(nullptr, CloseHandle), writer(nullptr, CloseHandle), job(nullptr, CloseHandle);
    if (host)
    {
        SECURITY_ATTRIBUTES sa{sizeof(sa), nullptr, TRUE};
        HANDLE a{}, b{};
        if (!CreatePipe(&a, &b, &sa, frameBufferBytes))
            return 1;
        surface.output.reset(a);
        writer.reset(b);
        if (!SetHandleInformation(a, HANDLE_FLAG_INHERIT, 0) || !CreatePipe(&a, &b, &sa, 0))
            return 1;
        reader.reset(a);
        surface.input.reset(b);
        if (!SetHandleInformation(b, HANDLE_FLAG_INHERIT, 0))
            return 1;
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = reader.get();
        si.hStdOutput = writer.get();
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        job.reset(CreateJobObject(nullptr, nullptr));
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        // Only the launcher starts applications with independent lifetimes.
        if (GetEnvironmentVariable(L"CORIG_LAUNCHER", nullptr, 0))
            limits.BasicLimitInformation.LimitFlags |= JOB_OBJECT_LIMIT_BREAKAWAY_OK;
        if (!SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation, &limits, sizeof limits))
            return 1;
    }
    else
    {
        // cmd may supply valid redirected handles without STARTF_USESTDHANDLES.
        // Attaching to the console would replace those pipe/file handles.
        HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
        HANDLE err = GetStdHandle(STD_ERROR_HANDLE);
        if ((!out || GetFileType(out) == FILE_TYPE_UNKNOWN) &&
            (!err || GetFileType(err) == FILE_TYPE_UNKNOWN))
            AttachConsole(ATTACH_PARENT_PROCESS);
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    if (!CreateProcess(python.c_str(), command.data(), nullptr, nullptr, TRUE,
                       CREATE_NO_WINDOW | (host ? CREATE_SUSPENDED : 0), nullptr, nullptr, &si, &pi))
    {
        if (!host)
        {
            DWORD count{};
            const char error[] = "Cannot launch the CoRig Python runtime. Check the runtime directory.\n";
            WriteFile(si.hStdError, error, sizeof(error) - 1, &count, nullptr);
        }
        return 1;
    }
    Handle process(pi.hProcess, CloseHandle), thread(pi.hThread, CloseHandle);
    if (host)
    {
        surface.worker = process.get();
        reader.reset();
        writer.reset();
        if (!AssignProcessToJobObject(job.get(), process.get()) || ResumeThread(thread.get()) == DWORD(-1))
        {
            TerminateProcess(process.get(), 1);
            return 1;
        }
        if (runSurface(instance, hidden, surface)) return 1;
    }
    else
        WaitForSingleObject(process.get(), INFINITE);
    DWORD result{};
    return GetExitCodeProcess(process.get(), &result) ? int(result) : 1;
}

#ifndef CORIG_ROOT
#include "setup.hpp"
#endif

#include "fast.hpp"

static string operationName(int argc, wchar_t **argv)
{
    return argc > 1 ? winrt::to_string(wstring(argv[1])) : string{};
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int)
{
    int argc{};
    auto argv = CommandLineToArgvW(GetCommandLine(), &argc);
    if (!argv)
        return 1;
    // Release only a console created for this GUI launch, never a caller's console.
    DWORD owner{};
    if ((argc == 1 || wstring(argv[1]) == L"--host" || wstring(argv[1]) == L"run" ||
         wstring(argv[1]) == L"launcher") && GetConsoleProcessList(&owner, 1) == 1 &&
        owner == GetCurrentProcessId() && GetFileType(GetStdHandle(STD_OUTPUT_HANDLE)) == FILE_TYPE_CHAR)
        FreeConsole();
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    bool host = argc >= 3 && wstring(argv[1]) == L"--host";
    bool hidden = host && wstring(argv[2]) == L"hidden";
    wchar_t exe[32768]{};
    GetModuleFileName(nullptr, exe, 32768);
    // Portable builds never consult the build machine, PATH or a registered Python.
#ifdef CORIG_ROOT
    const fs::path root(CORIG_ROOT), python(CORIG_PYTHON);
#else
    fs::path root;
    try {
        const int setup=offlineSetup(exe,argc,argv);
        if(setup>=0) return setup;
        root=activeRoot(fs::path(exe).parent_path());
    } catch(const exception &e) {
        if(argc==1) MessageBoxA(nullptr,e.what(),"CoRig",MB_ICONERROR);
        return 1;
    }
    // Uninstall must not load Python DLLs from the tree being retired.
    struct UninstallStage {
        fs::path path;
        ~UninstallStage(){ if(!path.empty()){ error_code ec; fs::remove_all(path,ec); } }
    } stage;
    // A read-only removal plan must not count its own interpreter as a live application.
    bool removal = argc>=2 && wstring(argv[1])==L"uninstall" && root!=fs::path(exe).parent_path();
    for(int i=2;removal && i<argc;++i) {
        const wstring option(argv[i]);
        removal = option==L"--gui" || option==L"--check" || option==L"--remove-skills" || option==L"--remove-settings";
    }
    if (removal) {
        try {
            unsigned long long id{};
            if (BCryptGenRandom(nullptr,reinterpret_cast<PUCHAR>(&id),sizeof(id),BCRYPT_USE_SYSTEM_PREFERRED_RNG)) return 1;
            auto temp=fs::path(exe).parent_path().parent_path()/(L"CoRig-remove-"+to_wstring(id));
            if(!fs::create_directory(temp)) return 1;
            stage.path=temp;
            for(auto item: {"runtime","sdk","locales","VERSION"})
                fs::copy(root/item,temp/item,fs::copy_options::recursive|fs::copy_options::skip_symlinks);
            root=temp;
        } catch(const exception &) { return 1; }
    }
    // A live host pins its version until the child and the window have closed.
    Handle lease(CreateFile((root/L"VERSION").c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr),CloseHandle);
    const auto python = root / L"runtime" / L"python.exe";
#endif
    if (argc == 4 && wstring(argv[1]) == L"--surface") {
        if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED))) return 1;
        int result = attachSurface(instance, root, argv[2], argv[3]);
        LocalFree(argv);
        CoUninitialize();
        return result;
    }
    if(!host) {
        try {
            if(auto result=fast::run(root,argc,argv))return *result;
        } catch(const fast::Failure& e) {
            return fast::report(operationName(argc,argv),e);
        } catch(const exception& e) {
            return fast::report(operationName(argc,argv),e);
        }
    }
    if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED)))return 1;
    auto script = root / "sdk" / (host ? "worker.py" : "cli.py");
    wstring command =
        quote(python.wstring()) + L" -I -B -X utf8 " + quote(script.wstring()) + L" " + quote(exe);
    bool desktop = argc == 1;
#ifndef CORIG_ROOT
    if (fs::is_directory(root / L"app") && (desktop || (argc == 2 && wstring(argv[1]) == L"--hidden")))
    {
        command += L" run " + quote((root / "app" / "main.py").wstring());
        if (!desktop)
            command += L" --hidden";
    }
    else
#endif
    if (desktop)
    {
        command += L" launcher";
    }
    else
    {
        if (argc == 2 && (fs::path(argv[1]).extension() == L".py" || fs::path(argv[1]).filename() == L"corig.toml"))
            command += L" run";
        for (int i = host ? 3 : 1; i < argc; ++i)
            command += L" " + quote(argv[i]);
    }
    LocalFree(argv);
    int result = launch(instance, host, hidden, python, root, command);
    if (desktop && result)
        MessageBox(nullptr, L"Startup failed. Check the application files, Python runtime and Microsoft Edge WebView2 Runtime.", L"CoRig", MB_ICONERROR);
    CoUninitialize();
    return result;
}
