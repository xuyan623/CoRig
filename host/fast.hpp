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

struct Failure : runtime_error {
    string code, body;
    Failure(string message,string failure_code,string json={})
        : runtime_error(message),code(failure_code),body(json){}
};
bool blank(char ch) {
    return ch==' '||ch=='\t'||ch=='\n'||ch=='\r'||ch=='\f'||ch=='\v';
}
string json_string(string_view text) {
    string out="\"";
    const char* hex="0123456789abcdef";
    for(unsigned char ch: text) {
        if(ch=='"'||ch=='\\'){out.push_back('\\');out.push_back(char(ch));}
        else if(ch=='\b')out+="\\b";
        else if(ch=='\f')out+="\\f";
        else if(ch=='\n')out+="\\n";
        else if(ch=='\r')out+="\\r";
        else if(ch=='\t')out+="\\t";
        else if(ch<0x20){out+="\\u00";out.push_back(hex[ch>>4]);out.push_back(hex[ch&15]);}
        else out.push_back(char(ch));
    }
    return out+'"';
}
string failure_option(string_view text) {
    for(size_t i=0;i<text.size();) {
        while(i<text.size()&&blank(text[i]))++i;
        auto start=i;
        while(i<text.size()&&!blank(text[i]))++i;
        auto word=text.substr(start,i-start);
        if(word.starts_with("--")) {
            while(word.ends_with(":")||word.ends_with(","))word.remove_suffix(1);
            return string(word);
        }
    }
    return {};
}
string failure_prefix(string_view text) {
    auto prefix=text.substr(0,text.find(':'));
    for(auto known:{"busy","disabled","expired","target_changed","confirm"})
        if(prefix==known)return string(prefix);
    return {};
}
string failure_json(const string& operation,string_view text,string_view code) {
    string resolved=failure_prefix(text);
    if(resolved.empty())resolved=string(code);
    string message=text.empty()?resolved:string(text);
    string hint=resolved=="exists"?string("Choose a new file or --overwrite"):"corig "+operation+" --help";
    return "{\"error\": "+json_string(message)+", \"operation\": "+json_string(operation)+
           ", \"option\": "+json_string(failure_option(message))+", \"code\": "+json_string(resolved)+
           ", \"hint\": "+json_string(hint)+"}";
}
string json_code(string_view body) {
    auto at=body.find("\"code\"");
    if(at==string_view::npos)return {};
    at=body.find(':',at+6);
    if(at==string_view::npos)return {};
    ++at;
    while(at<body.size()&&blank(body[at]))++at;
    if(at>=body.size()||body[at]!='"')return {};
    auto end=body.find('"',at+1);
    if(end==string_view::npos)return {};
    return string(body.substr(at+1,end-at-1));
}
string system_code(DWORD value) {
    if(value==ERROR_FILE_EXISTS||value==ERROR_ALREADY_EXISTS)return "exists";
    if(value==ERROR_ACCESS_DENIED)return "PermissionError";
    if(value==ERROR_FILE_NOT_FOUND||value==ERROR_PATH_NOT_FOUND)return "FileNotFoundError";
    return "OSError";
}
string existing_output(const fs::path& file) {
    return "Output file already exists: "+winrt::to_string(file.wstring());
}
Failure remote_failure(string body) {
    bool json=body.starts_with("{")&&body.ends_with("}");
    string code=json?json_code(body):failure_prefix(body);
    if(code.empty())code="RuntimeError";
    if(json)return Failure(body,code,body);
    return Failure(body.empty()?"Remote failure":body,code);
}
int report(const string& operation,const Failure& failure) {
    string line=failure.body.empty()?failure_json(operation,failure.what(),failure.code):failure.body;
    line.push_back('\n');
    DWORD written{};
    WriteFile(GetStdHandle(STD_ERROR_HANDLE),line.data(),DWORD(line.size()),&written,nullptr);
    return failure.code=="UsageError"?2:1;
}
int report(const string& operation,const exception& error) {
    string text=error.what();
    string code=failure_prefix(text);
    if(code.empty())code="RuntimeError";
    return report(operation,Failure(text.empty()?code:text,code));
}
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
        throw Failure("Cannot write reply or output","OSError");
}
string receive(HANDLE h,DWORD limit=65536) {
    DWORD count=0;
    auto start=GetTickCount64();
    while(true) {
        if(!PeekNamedPipe(h,nullptr,0,nullptr,nullptr,&count))throw Failure("Application disconnected","EOFError");
        if(count) break;
        if(GetTickCount64()-start>25000)throw Failure("Application response timeout","TimeoutError");
        if(GetTickCount64()-start<3)SwitchToThread();else Sleep(1);
    }
    if(count>limit)throw Failure("Oversize response","RuntimeError");
    string data(count,0);
    DWORD read=0;
    if(!ReadFile(h,data.data(),count,&read,nullptr)||read!=count)throw Failure("Short response","EOFError");
    return data;
}
// Interoperate with multiprocessing.connection's SHA256 challenge in both directions.
string mac(const string& key,string_view msg) {
    string out(32,0);
    // The Windows API declares mutable pointers even for its two input buffers.
    if(BCryptHash(BCRYPT_HMAC_SHA256_ALG_HANDLE,
                  reinterpret_cast<PUCHAR>(const_cast<char*>(key.data())),static_cast<ULONG>(key.size()),
                  reinterpret_cast<PUCHAR>(const_cast<char*>(msg.data())),static_cast<ULONG>(msg.size()),
                  reinterpret_cast<PUCHAR>(out.data()),32)<0)
        throw Failure("HMAC unavailable","OSError");
    return "{sha256}"+out;
}
void authenticate(HANDLE pipe,const string& secret) {
    auto challenge=receive(pipe,256);
    if(!challenge.starts_with("#CHALLENGE#{sha256}"))throw Failure("Unexpected authentication method","AuthenticationError");
    write(pipe,mac(secret,challenge.substr(11)));
    if(receive(pipe,256)!="#WELCOME#")throw Failure("Authentication failed","AuthenticationError");
    string random(40,0);
    if(BCryptGenRandom(nullptr,reinterpret_cast<PUCHAR>(random.data()),40,BCRYPT_USE_SYSTEM_PREFERRED_RNG)<0)
        throw Failure("Random source unavailable","OSError");
    string msg="{sha256}"+random;
    write(pipe,"#CHALLENGE#"+msg);
    auto answer=receive(pipe,256), expected=mac(secret,msg);
    unsigned diff=0;
    if(answer.size()!=expected.size())throw Failure("Invalid server","AuthenticationError");
    for(size_t i=0;i<answer.size();i++)diff|=answer[i]^expected[i];
    if(diff)throw Failure("Invalid server","AuthenticationError");
    write(pipe,"#WELCOME#");
}
bool valid(wstring_view id) {
    return id.size()==16 && id.find_first_not_of(L"0123456789abcdef")==wstring::npos;
}
bool blocked_parent(const fs::path& folder) {
    error_code ec;
    fs::path current=folder;
    while(!current.empty()&&!fs::exists(current,ec)) {
        auto parent=current.parent_path();
        if(parent==current)return false;
        current=parent;
    }
    return !current.empty()&&fs::exists(current,ec)&&!fs::is_directory(current,ec);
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
    if(result.starts_with("!"))throw remote_failure(result.substr(1));
    if(!file.empty() && result.starts_with("+")) {
        result.erase(0,1);
        auto payload=receive(h.get(),34*1024*1024);
        // Match the Python writer without relaxing exclusive creation.
        auto parent=file.parent_path();
        if(!parent.empty()) {
            if(blocked_parent(parent))
                throw Failure("Cannot create output directory: "+winrt::to_string(parent.wstring()),"exists");
            error_code ec;
            fs::create_directories(parent,ec);
            if(ec)throw Failure("Cannot create output directory: "+winrt::to_string(parent.wstring()),system_code(DWORD(ec.value())));
        }
        error_code existing_ec;
        if(fs::exists(file,existing_ec)||fs::is_symlink(file,existing_ec))throw Failure(existing_output(file),"exists");
        Handle dest(CreateFileW(file.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr),CloseHandle);
        if(dest.get()==INVALID_HANDLE_VALUE) {
            const DWORD error=GetLastError();
            if(error==ERROR_FILE_EXISTS||error==ERROR_ALREADY_EXISTS)throw Failure(existing_output(file),"exists");
            throw Failure("Cannot create output file: "+winrt::to_string(file.wstring())+" (WinError "+to_string(error)+")",system_code(error));
        }
        write(dest.get(),string_view(payload).substr(1));
    }
    return result;
}
optional<int> discovery(const fs::path& root,int argc,wchar_t** argv,const wstring& op) {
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
            const bool guide=argc>3 && wstring(argv[argc-1])==L"--guide";
            for(int i=2;i<argc-int(guide);i++){
                auto row=lookup((guide?L"guide-":L"ui-")+wstring(argv[i]));
                if(row.empty())return {};
                if(i>2)json+=",";
                json+=row;
            }
            json+="]";
        }
        if(!json.empty()){write(GetStdHandle(STD_OUTPUT_HANDLE),json+"\n");return 0;}
    }
    return {};
}

optional<int> run(const fs::path& root,int argc,wchar_t** argv) {
    // Scoped discovery and ambiguous targets must pass through the canonical parser.

    int targets=0;
    for(int i=1;i<argc;i++){
        wstring token=argv[i];
        if(token.starts_with(L"--app="))return {};
        if(token==L"--app" && ++targets>1)return {};
    }
    if(argc<2||!environment(L"CORIG_PYTHON_CLI").empty())return {};
    const wstring op=argv[1];
    if(auto result=discovery(root,argc,argv,op))return result;
    if (GetEnvironmentVariableW(L"CORIG_SCOPE", nullptr, 0)) return {};
    const vector<wstring> supported={L"list",L"status",L"read",L"call",L"batch",L"inspect",L"capture",L"ui",L"observe"};
    if(find(supported.begin(),supported.end(),op)==supported.end())return {};
    if(op==L"ui"&&(argc<3||wstring(argv[2])==L"review"||wstring(argv[2])==L"capture"))return {};
    wstring id;
    fs::path output;
    string args="CR6";
    for(int i=1;i<argc;i++) {
        wstring s=argv[i];
        // Inventory projections belong to the client, including when attached to an older worker.
        if((op==L"ui"||op==L"inspect")&&(s.starts_with(L"--summary-only")||s.starts_with(L"--slice")))return {};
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
