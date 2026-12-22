// The offline installer is the portable host followed by its exact ZIP and a footer.
// Extraction always runs in a new private directory and never writes into the target.
#include <fstream>
#include <array>
#include <bcrypt.h>
#pragma comment(lib, "bcrypt.lib")

static int waitChild(const fs::path &file, wstring args)
{
    STARTUPINFO si{sizeof(si)};
    si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    si.hStdOutput=GetStdHandle(STD_OUTPUT_HANDLE);
    si.hStdError=GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION pi{};
    wstring line = quote(file.wstring()) + args;
    if (!CreateProcess(file.c_str(),line.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,nullptr,&si,&pi))
        throw runtime_error("Cannot start setup process");
    Handle process(pi.hProcess,CloseHandle), thread(pi.hThread,CloseHandle);
    WaitForSingleObject(process.get(),INFINITE);
    DWORD status{};
    return GetExitCodeProcess(process.get(),&status) ? int(status) : 1;
}

static int offlineSetup(const fs::path &exe, int argc, wchar_t **argv)
{
    ifstream stream(exe, ios::binary);
    stream.seekg(-16,ios::end);
    uint64_t size{};
    char magic[8]{};
    stream.read(reinterpret_cast<char*>(&size),8);
    stream.read(magic,8);
    if (!stream || string(magic,8)!="CRIGZIP3") return -1;
    array<unsigned long long,2> id{};
    if (BCryptGenRandom(nullptr,reinterpret_cast<PUCHAR>(id.data()),sizeof(id),BCRYPT_USE_SYSTEM_PREFERRED_RNG))
        throw runtime_error("Cannot create staging name");
    // Prefer the download volume, including when the system drive has little space.
    auto base = exe.parent_path();
    for(int i=1;i+1<argc;++i)
        if(wstring(argv[i])==L"--path" && fs::is_directory(fs::path(argv[i+1]).parent_path()))
            base=fs::path(argv[i+1]).parent_path();
    auto dir = base / (L"CoRig-"+to_wstring(id[0])+to_wstring(id[1]));
    error_code ec;
    if (!fs::create_directory(dir,ec)) {
        dir=fs::temp_directory_path()/dir.filename();
        if (!fs::create_directory(dir)) throw runtime_error("Cannot stage installer");
    }
    struct Cleanup {
        fs::path path;
        ~Cleanup() { error_code ignored; fs::remove_all(path,ignored); }
    } cleanup{dir};
    auto zip=dir/L"kit.zip";
    stream.seekg(-16-static_cast<streamoff>(size),ios::end);
    ofstream archive(zip,ios::binary);
    vector<char> buffer(1024*1024);
    while(size) {
        auto n=min<uint64_t>(size,buffer.size());
        if (!stream.read(buffer.data(),n) || !archive.write(buffer.data(),n))
            throw runtime_error("Cannot read offline package");
        size-=n;
    }
    archive.close();
    wchar_t system[MAX_PATH]{};
    GetSystemDirectory(system,MAX_PATH);
    if (waitChild(fs::path(system)/L"tar.exe",L" -xf "+quote(zip.wstring())+L" -C "+quote(dir.wstring())))
        throw runtime_error("Cannot extract offline package");
    wstring args=L" install";
    if (argc==1) args+=L" --gui";
    for (int i=1;i<argc;++i) args+=L" "+quote(argv[i]);
    return waitChild(dir/L"CoRig/corig.exe",args);
}

// current.json is a single JSON string. Accept only a direct version directory.
static fs::path activeRoot(const fs::path &base)
{
    auto pointer=base/L"current.json";
    if (!fs::exists(pointer) || fs::exists(base/L"app") || fs::exists(base/L"sdk")) return base;
    ifstream input(pointer);
    string value;
    getline(input,value);
    if (value.size()<3 || value.front()!='"' || value.back()!='"')
        throw runtime_error("Invalid CoRig version pointer");
    value=value.substr(1,value.size()-2);
    if (value.empty() || !isdigit(static_cast<unsigned char>(value[0])) ||
        value.find_first_not_of("0123456789.-abcdefghijklmnopqrstuvwxyz")!=string::npos)
        throw runtime_error("Invalid CoRig version");
    return base/"versions"/value;
}
