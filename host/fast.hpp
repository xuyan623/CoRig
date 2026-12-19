// A one-shot native client for an already running application. No device logic lives here.
#include <bcrypt.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Data.Json.h>
#include <optional>
#include <vector>
#pragma comment(lib,"bcrypt.lib")
#pragma comment(lib,"windowsapp.lib")

namespace fast {
using namespace winrt::Windows::Data::Json;
string bytes(const fs::path& path) {
    ifstream file(path,ios::binary);
    return string(istreambuf_iterator<char>(file),{});
}
wstring environment(const wchar_t* key) {
    wstring value(GetEnvironmentVariableW(key,nullptr,0),0);
    if(!value.empty())value.resize(GetEnvironmentVariableW(key,value.data(),DWORD(value.size())));
    return value;
}
fs::path sessions(fs::path root) {
    if (auto data=environment(L"CORIG_DATA"); !data.empty()) return fs::path(data)/L"config/sessions";
    auto home=root.parent_path().filename()==L"versions"?root.parent_path().parent_path():root;
    if (fs::exists(home/L"storage.json")) {
        winrt::init_apartment(winrt::apartment_type::single_threaded);
        auto spec=JsonObject::Parse(winrt::to_hstring(bytes(home/L"storage.json")));
        auto base=fs::path(spec.GetNamedString(L"data").c_str())/L"config";
        if(spec.HasKey(L"config"))base=spec.GetNamedString(L"config").c_str();
        return base/L"sessions";
    }
    if(fs::exists(root/L".portable"))return root/L"data/config/sessions";
    return fs::path(environment(L"LOCALAPPDATA"))/L"CoRig/prototype/sessions";
}
void write(HANDLE h,string_view data) {
    DWORD n=0;
    if(!WriteFile(h,data.data(),DWORD(data.size()),&n,nullptr)||n!=data.size())
        throw runtime_error("Cannot write reply or output");
}
string receive(HANDLE h,DWORD limit=65536) {
    DWORD count=0;
    auto start=GetTickCount64();
    while(true) {
        if(!PeekNamedPipe(h,nullptr,0,nullptr,nullptr,&count))throw runtime_error("Application disconnected");
        if(count) break;
        if(GetTickCount64()-start>25000)throw runtime_error("Application response timeout");
        if(GetTickCount64()-start<3)SwitchToThread();else Sleep(1);
    }
    if(count>limit)throw runtime_error("Oversize response");
    string data(count,0);
    DWORD read=0;
    if(!ReadFile(h,data.data(),count,&read,nullptr)||read!=count)throw runtime_error("Short response");
    return data;
}
// Interoperate with multiprocessing.connection's SHA256 challenge in both directions.
string mac(const string& key,string_view msg) {
    string out(32,0);
    if(BCryptHash(BCRYPT_HMAC_SHA256_ALG_HANDLE,(PUCHAR)key.data(),ULONG(key.size()),
                  (PUCHAR)msg.data(),ULONG(msg.size()),(PUCHAR)out.data(),32)<0)
        throw runtime_error("HMAC unavailable");
    return "{sha256}"+out;
}
void authenticate(HANDLE pipe,const string& secret) {
    auto challenge=receive(pipe,256);
    if(!challenge.starts_with("#CHALLENGE#{sha256}"))throw runtime_error("Unexpected authentication method");
    write(pipe,mac(secret,challenge.substr(11)));
    if(receive(pipe,256)!="#WELCOME#")throw runtime_error("Authentication failed");
    string random(40,0);
    if(BCryptGenRandom(nullptr,(PUCHAR)random.data(),40,BCRYPT_USE_SYSTEM_PREFERRED_RNG)<0)
        throw runtime_error("Random source unavailable");
    string msg="{sha256}"+random;
    write(pipe,"#CHALLENGE#"+msg);
    auto answer=receive(pipe,256), expected=mac(secret,msg);
    unsigned diff=0;
    if(answer.size()!=expected.size())throw runtime_error("Invalid server");
    for(size_t i=0;i<answer.size();i++)diff|=answer[i]^expected[i];
    if(diff)throw runtime_error("Invalid server");
    write(pipe,"#WELCOME#");
}
bool valid(wstring_view id) {
    return id.size()==16 && id.find_first_not_of(L"0123456789abcdef")==wstring::npos;
}
// Only fall back before dispatch. Never replay an operation after a transport failure.
optional<string> invoke(const fs::path& folder,const wstring& id,const string& request,const fs::path& file) {
    if(!valid(id)||!fs::exists(folder/(id+L".fast")))return {};
    auto secret=bytes(folder/id);
    if(secret.size()!=32)return {};
    wstring address=L"\\\\.\\pipe\\corig-r1-"+id;
    Handle h(CreateFileW(address.c_str(),GENERIC_READ|GENERIC_WRITE,0,nullptr,OPEN_EXISTING,
                         SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION,nullptr),CloseHandle);
    if(h.get()==INVALID_HANDLE_VALUE)return {};
    DWORD mode=PIPE_READMODE_MESSAGE;
    if(!SetNamedPipeHandleState(h.get(),&mode,nullptr,nullptr))return {};
    authenticate(h.get(),secret);
    write(h.get(),request);
    auto result=receive(h.get(),34*1024*1024);
    if(result.starts_with("!"))throw runtime_error(result.substr(1));
    if(!file.empty() && result.starts_with("+")) {
        result.erase(0,1);
        auto payload=receive(h.get(),34*1024*1024);
        Handle dest(CreateFileW(file.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr),CloseHandle);
        if(dest.get()==INVALID_HANDLE_VALUE)throw runtime_error("Choose a new writable output file");
        write(dest.get(),string_view(payload).substr(1));
    }
    return result;
}
optional<int> run(const fs::path& root,int argc,wchar_t** argv) {
    // Scoped discovery and ambiguous targets must pass through the canonical parser.
    if (GetEnvironmentVariableW(L"CORIG_SCOPE", nullptr, 0)) return {};
    int targets=0;
    for(int i=1;i<argc;i++){
        wstring token=argv[i];
        if(token.starts_with(L"--app="))return {};
        if(token==L"--app" && ++targets>1)return {};
    }
    if(argc<2||!environment(L"CORIG_PYTHON_CLI").empty())return {};
    const wstring op=argv[1];
    // Only generated names are eligible. Unknown or extended queries use the SDK.
    if(fs::is_directory(root/L"api")) {
        auto lookup=[&](wstring name) {
            if(name.empty()||name.find_first_not_of(L"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=wstring::npos)return string{};
            return bytes(root/L"api"/(name+L".json"));
        };
        string json;
        if(op==L"capabilities"&&argc==2)json=lookup(op);
        if(op==L"ui"&&argc==3&&wstring(argv[2])==L"catalog")json=lookup(argv[2]);
        if(op==L"ui"&&argc==4&&wstring(argv[2])==L"describe")json=lookup(L"ui-"+wstring(argv[3]));
        if(op==L"describe"&&argc>2) {
            json="[";
            for(int i=2;i<argc;i++){
                auto row=lookup(L"ui-"+wstring(argv[i]));
                if(row.empty())return {};
                if(i>2)json+=",";
                json+=row;
            }
            json+="]";
        }
        if(!json.empty()){write(GetStdHandle(STD_OUTPUT_HANDLE),json+"\n");return 0;}
    }
    const vector<wstring> supported={L"list",L"status",L"read",L"call",L"batch",L"inspect",L"capture",L"ui",L"observe"};
    if(find(supported.begin(),supported.end(),op)==supported.end())return {};
    if(op==L"ui"&&(argc<3||wstring(argv[2])==L"review"||wstring(argv[2])==L"capture"))return {};
    wstring id;
    fs::path output;
    string args="CR6";
    for(int i=1;i<argc;i++) {
        wstring s=argv[i];
        if(s==L"--overwrite"||s.starts_with(L"--output-dir")||s==L"--help"||s==L"-h"||s.starts_with(L"--output="))return {};
        if(s==L"--app"&&i+1<argc) { if(!id.empty())return {};id=argv[++i];continue; }
        if(s==L"--output"&&i+1<argc) {
            if(!output.empty()||(op!=L"capture"&&op!=L"observe"&&op!=L"read"))return {};
            output=fs::absolute(argv[++i]);s=L"--output";
            args+=winrt::to_string(s);args.push_back(0);s=output.wstring();
        }
        args+=winrt::to_string(s);args.push_back(0);
    }
    if(op!=L"list" && !valid(id))return {};
    auto folder=sessions(root);
    string result;
    if(op==L"list"&&argc==2) {
        result="[";
        if(fs::is_directory(folder))for(const auto& item:fs::directory_iterator(folder)) {
            auto name=item.path().filename().wstring();
            if(!valid(name))continue;
            auto summary=invoke(folder,name,"CR6list",{});
            if(!summary)return {};
            if(result.size()>1)result+=",";
            result+=*summary;
        }
        result+="]";
    } else {
        if(!valid(id)||(op==L"capture"&&output.empty()))return {};
        auto answer=invoke(folder,id,args,output);
        if(!answer)return {};
        result=*answer;
    }
    if(GetStdHandle(STD_OUTPUT_HANDLE))write(GetStdHandle(STD_OUTPUT_HANDLE),result+"\n");
    return 0;
}
}
