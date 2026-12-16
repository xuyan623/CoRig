// Python owns composition. This process owns Qt objects and the SDK2 plugin lifetime.
#include "app/controller.h"
#include "quick/renderers.h"
#include "quick/icon_provider.h"
#include "core/run_mode.h"
#include <QGuiApplication>
#include <QPalette>
#include <QStyleHints>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickStyle>
#include <QQuickWindow>
#include <QCborMap>
#include <QBuffer>
#include <QTimer>
#include <QThread>
#include <QWindow>
#include <iostream>
#include <fcntl.h>
#include <io.h>
#include <QQuickItem>
#include <QFile>
#include <QSettings>
#include <QEventLoop>
#include <thread>
#include <cstdio>

using namespace corig;

// Keep the GUI event loop responsive while an instrument completes asynchronous IO.
static QVariant execute(Controller &owner, const QString &op, const QVariantMap &args)
{
    auto result = owner.command(op,args);
    auto id = result.toMap().value("job").toString();
    if (id.isEmpty()) return result;
    QEventLoop pending;
    QObject::connect(&owner,&Controller::jobFinished,&pending,[&](QString key){
        if (key == id) pending.quit();
    });
    QTimer::singleShot(20000,&pending,&QEventLoop::quit);
    if (owner.job(id).value("state") == "running") pending.exec();
    auto entry = owner.job(id);
    if (entry.value("state") != "complete")
        throw Error(entry.value("error","Instrument timeout").toString());
    return entry.value("result");
}

static QQuickItem *findPanel(QQuickItem *item, const QString &name)
{
    if (item->objectName() == name) return item;
    for (auto child : item->childItems())
        if (auto found = findPanel(child,name)) return found;
    return nullptr;
}

static QByteArray capture(QQuickWindow *window, const QString &panel)
{
    // A selected tab and its controls must finish layout before the render pass.
    QEventLoop layout;
    QTimer::singleShot(110,&layout,&QEventLoop::quit);
    layout.exec();
    auto image = window->grabWindow();
    if (image.isNull()) throw Error("Failed to render instrument window");
    if (!panel.isEmpty()) {
        auto item = findPanel(window->contentItem(),panel);
        if (!item || !item->isVisible()) throw Error("View is absent or on an inactive tab");
        auto rect = item->mapRectToScene(item->boundingRect());
        const auto scale = image.devicePixelRatio();
        image = image.copy(QRectF(rect.topLeft()*scale,rect.size()*scale).toAlignedRect());
    }
    QByteArray bytes;
    QBuffer buffer(&bytes);
    buffer.open(QIODevice::WriteOnly);
    if (!image.save(&buffer,"PNG")) throw Error("Could not encode PNG");
    return bytes;
}

// Bind both native controls and the SDK's Theme singleton to the same token map.
static void applyPalette(QGuiApplication &app, QQmlApplicationEngine &qml, Controller &owner,
                         const QVariantMap &colors)
{
    const auto mode = colors.value("mode").toString();
    app.styleHints()->setColorScheme(mode == "light" ? Qt::ColorScheme::Light : Qt::ColorScheme::Dark);
    auto color = [&](const char *key) { return QColor(colors.value(key).toString()); };
    QPalette palette;
    for (auto role : {QPalette::Window, QPalette::Button, QPalette::ToolTipBase, QPalette::AlternateBase})
        palette.setColor(role, color("raised"));
    for (auto role : {QPalette::Base, QPalette::Dark, QPalette::Shadow})
        palette.setColor(role, color("input"));
    for (auto role : {QPalette::Text, QPalette::ButtonText, QPalette::WindowText, QPalette::ToolTipText}) {
        palette.setColor(role, color("text"));
        palette.setColor(QPalette::Disabled, role, color("muted"));
    }
    for (auto role : {QPalette::Light, QPalette::Midlight, QPalette::Mid})
        palette.setColor(role, color("border"));
    palette.setColor(QPalette::PlaceholderText, color("muted"));
    palette.setColor(QPalette::Highlight, color("accent"));
    palette.setColor(QPalette::HighlightedText, color("on_accent"));
    palette.setColor(QPalette::Link, color("accent"));
    app.setPalette(palette);
    qml.rootContext()->setContextProperty("rigPalette", colors);
    if (owner.theme() != mode) execute(owner, "preferences.set", {{"theme", mode}});
}

// Qt's vector of points otherwise becomes CBOR undefined. Preserve the original
// double precision and avoid allocating a QVariant for every coordinate.
static QVariant displayData(const QVariant &result)
{
    auto data = result.toMap();
    if (data.value("kind") != "plot") return result;
    auto channels = data.value("channels").toList();
    for (auto &entry : channels) {
        auto channel = entry.toMap();
        const auto points = channel.value("points");
        if (points.metaType() != QMetaType::fromType<QVector<QPointF>>()) continue;
        const auto series = points.value<QVector<QPointF>>();
        static_assert(sizeof(QPointF) == 2 * sizeof(double));
        channel["points"] = QByteArray(reinterpret_cast<const char *>(series.constData()),
                                      series.size() * sizeof(QPointF));
        entry = channel;
    }
    data["channels"] = channels;
    return data;
}

// Length-prefixed CBOR is private to this worker. No listening socket or shared registry.
static void serve(QGuiApplication &app, Controller &owner, QQmlApplicationEngine &qml, bool hidden)
{
    for (;;) {
        quint32 size;
        if (fread(&size,4,1,stdin)!=1 || size>32*1024*1024) break;
        QByteArray body(size,Qt::Uninitialized);
        if (fread(body.data(),1,size,stdin)!=size) break;
        auto command = QCborValue::fromCbor(body).toVariant().toMap();
        auto op = command.value("op").toString();
        auto args = command.value("args").toMap();
        QVariantMap reply;
        QMetaObject::invokeMethod(&owner,[&]{
            try {
                if (op=="palette") {
                    applyPalette(app, qml, owner, args);
                    reply["result"] = true;
                } else if (op=="mount") {
                    qml.rootContext()->setContextProperty("backgroundOnly",hidden);
                    for (const auto &spec: args.value("windows").toList()) {
                        const auto count = qml.rootObjects().size();
                        qml.setInitialProperties(spec.toMap());
                        qml.loadFromModule("CoRig","Dashboard");
                        if (qml.rootObjects().size()==count) throw Error("Could not load instrument dashboard");
                    }
                    reply["result"] = true;
                } else if (op=="tab") {
                    // Traverse the visual tree: repeated QML controls need not be QObject children.
                    QQuickItem *bar = nullptr;
                    const auto key = "tabs." + args.value("key").toString();
                    for (auto obj : qml.rootObjects()) {
                        if (obj->objectName()!=args.value("window").toString()) continue;
                        QList<QQuickItem*> pending{qobject_cast<QQuickWindow*>(obj)->contentItem()};
                        while (!pending.isEmpty()) {
                            auto item = pending.takeLast();
                            if (item->objectName()==key) { bar=item; break; }
                            pending.append(item->childItems());
                        }
                    }
                    const auto index = args.value("index",-1).toInt();
                    if (!bar || index<0 || index>=bar->property("count").toInt())
                        throw Error("Unknown tab or index");
                    bar->setProperty("currentIndex",index);
                    reply["result"]=bar->property("currentIndex");
                } else if (op=="screen" || op=="window") {
                    auto name = args.value("window","dashboard").toString();
                    QQuickWindow *window = nullptr;
                    for (auto obj : qml.rootObjects())
                        if (obj->objectName()==name) window=qobject_cast<QQuickWindow*>(obj);
                    if (!window) throw Error("Unknown window: "+name);
                    if (op=="screen") reply["result"]=capture(window,args.value("panel").toString());
                    else reply["result"]=QVariantMap{{"visible",window->isVisible()&&!hidden},
                        {"minimized",window->visibility()==QWindow::Minimized},
                        {"hwnd",hidden?0:qint64(window->winId())},
                        {"closed",window->property("closedByUser")},{"shows",window->property("showCount")},{"activations",window->property("activationCount")}};
                } else if (op=="quit") reply["result"]=true;
                else if (op=="view.read") reply["result"]=displayData(execute(owner,op,args));
                else reply["result"]=execute(owner,op,args);
            } catch (const std::exception &e) { reply["error"]=QString::fromUtf8(e.what()); }
        },Qt::BlockingQueuedConnection);
        auto encoded=QCborValue::fromVariant(reply).toCbor();
        size=encoded.size();
        if (fwrite(&size,4,1,stdout)!=1 || fwrite(encoded.data(),1,size,stdout)!=size || fflush(stdout) || op=="quit") break;
    }
    QMetaObject::invokeMethod(&app,&QCoreApplication::quit,Qt::QueuedConnection);
}

int main(int argc,char **argv)
{
    if (argc!=3) return 2;
    _setmode(_fileno(stdin),_O_BINARY);
    _setmode(_fileno(stdout),_O_BINARY);
    QGuiApplication app(argc,argv);
    app.styleHints()->setColorScheme(Qt::ColorScheme::Dark);
    app.setOrganizationName("CoRig");
    app.setApplicationName("Instruments");
    app.setApplicationVersion("0.4.4");
    app.setQuitOnLastWindowClosed(false);
    QQuickStyle::setStyle("Basic");
    app.setFont(QFont("Microsoft YaHei UI",10));
    qmlRegisterType<NativePlot>("CoRig.Native",1,0,"NativePlot");
    qmlRegisterType<NativeAttitude>("CoRig.Native",1,0,"NativeAttitude");
    qmlRegisterType<NativeSixDof>("CoRig.Native",1,0,"NativeSixDof");
    try {
        Controller owner(app.arguments().at(1));
        QQmlApplicationEngine qml;
        qml.addImageProvider("icons",new IconProvider);
        owner.attachUi(&qml);
        std::thread input(serve,std::ref(app),std::ref(owner),std::ref(qml),app.arguments().at(2)=="hidden");
        const auto status=app.exec();
        input.join();
        owner.shutdown();
        return status;
    } catch (const std::exception &e) {
        fprintf(stderr,"%s\n",e.what());
        return 1;
    }
}
