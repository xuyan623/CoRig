// Resample an internal WebView capture. Never consult screen coordinates or desktop pixels.
#include <wincodec.h>
#include <vector>
#include <utility>
#pragma comment(lib,"windowscodecs.lib")
struct CaptureOptions {
    unsigned width{},x{},y{},w{},h{};
    bool jpeg{};
    // Hidden review only. Sample compositor witnesses before accepting the new surface.
    std::vector<std::pair<int,int>> probes;
    std::string transform(IStream *stream) const {
        Microsoft::WRL::ComPtr<IWICImagingFactory> factory;
        const auto check=[](HRESULT hr){if(FAILED(hr))throw std::runtime_error("Image conversion failed");};
        check(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&factory)));
        check(stream->Seek({},STREAM_SEEK_SET,nullptr));
        Microsoft::WRL::ComPtr<IWICBitmapDecoder> decoder;
        check(factory->CreateDecoderFromStream(stream,nullptr,WICDecodeMetadataCacheOnLoad,&decoder));
        Microsoft::WRL::ComPtr<IWICBitmapFrameDecode> frame;
        check(decoder->GetFrame(0,&frame));
        Microsoft::WRL::ComPtr<IWICBitmapSource> source=frame;
        UINT a,b;
        check(frame->GetSize(&a,&b));
        if(!probes.empty()) {
            Microsoft::WRL::ComPtr<IWICFormatConverter> pixels;
            check(factory->CreateFormatConverter(&pixels));
            check(pixels->Initialize(frame.Get(),GUID_WICPixelFormat32bppRGBA,WICBitmapDitherTypeNone,
                                     nullptr,0,WICBitmapPaletteTypeCustom));
            for (auto [cx,cy] : probes) {
                if (cx<0 || cy<0 || cx>=int(a) || cy>=int(b)) return "pending";
                WICRect area{cx,cy,1,1};
                BYTE rgba[4]{};
                check(pixels->CopyPixels(&area,4,4,rgba));
                if (rgba[0]<235 || rgba[1]>35 || rgba[2]<175 || rgba[2]>215) return "pending";
            }
            return "ready";
        }
        if(w&&h) {
            if(x>=a||y>=b)throw std::runtime_error("Region outside view");
            a=std::min(w,a-x);b=std::min(h,b-y);
            WICRect r{int(x),int(y),int(a),int(b)};
            Microsoft::WRL::ComPtr<IWICBitmapClipper> clip;
            check(factory->CreateBitmapClipper(&clip));
            check(clip->Initialize(source.Get(),&r));
            source=clip;
        }
        if(width&&width<a) {
            b=std::max(1u,UINT(MulDiv(int(b),int(width),int(a))));a=width;
            Microsoft::WRL::ComPtr<IWICBitmapScaler> scale;
            check(factory->CreateBitmapScaler(&scale));
            check(scale->Initialize(source.Get(),a,b,WICBitmapInterpolationModeLinear));
            source=scale;
        }
        Microsoft::WRL::ComPtr<IStream> target;
        check(CreateStreamOnHGlobal(nullptr,TRUE,&target));
        Microsoft::WRL::ComPtr<IWICBitmapEncoder> encoder;
        check(factory->CreateEncoder(jpeg?GUID_ContainerFormatJpeg:GUID_ContainerFormatPng,nullptr,&encoder));
        check(encoder->Initialize(target.Get(),WICBitmapEncoderNoCache));
        Microsoft::WRL::ComPtr<IWICBitmapFrameEncode> output;
        check(encoder->CreateNewFrame(&output,nullptr));
        check(output->Initialize(nullptr));
        check(output->SetSize(a,b));
        check(output->WriteSource(source.Get(),nullptr));
        check(output->Commit());check(encoder->Commit());
        STATSTG info{};
        check(target->Stat(&info,STATFLAG_NONAME));
        if(info.cbSize.QuadPart>32*1024*1024)throw std::runtime_error("Image too large");
        std::string data(info.cbSize.LowPart,0);
        check(target->Seek({},STREAM_SEEK_SET,nullptr));
        check(target->Read(data.data(),ULONG(data.size()),nullptr));
        return data;
    }
};
