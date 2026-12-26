// GuitarMood's window without Python: Qt draws the app's own QML, and a Blood library answers it (blood/window).
//
//   guitarmood-host LIB.so QML_DIR Panel.qml [--size WxH] [--with NAME=File.qml].. [--only NAME,..] [--test]
//                   [--eval JS] [--click X,Y] [--ms N] [--shot FILE.png]
//
// --with: another object the bridges and the panel find by name, from QML. --only: just these bridges. --test: the library's
// test bridge too. --shot: a picture after --ms (700), then quit. The host names no bridge (core.h).
#include "core.h"
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QMouseEvent>
#include <QQmlExpression>
#include <QQuickWindow>
#include <dlfcn.h>

int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    const QStringList a = app.arguments();
    if (a.size() < 4) return fprintf(stderr, "usage: guitarmood-host LIB.so QML_DIR Panel.qml [options, see main.cpp]\n"), 2;
    int w = 1200, h = 800, ms = 700;
    QString shot, eval, click;
    QStringList with, only;
    bool test = false;
    for (int i = 4; i < a.size(); ++i) {
        if (a[i] == "--test") { test = true; continue; }
        if (i + 1 >= a.size()) return fprintf(stderr, "%s needs a value\n", qPrintable(a[i])), 2;
        const QString o = a[i], v = a[++i];
        if (o == "--size") w = v.section('x', 0, 0).toInt(), h = v.section('x', 1).toInt();
        else if (o == "--shot") shot = v;
        else if (o == "--eval") eval = v;
        else if (o == "--click") click = v;
        else if (o == "--ms") ms = v.toInt();
        else if (o == "--with") with << v;
        else if (o == "--only") only = v.split(',');
        else return fprintf(stderr, "what is %s?\n", qPrintable(o)), 2;
    }
    if (!qEnvironmentVariableIsSet("GUITARMOOD_REPO"))  // QML_DIR is guitarmood/src/guitarmood/qml in it
        qputenv("GUITARMOOD_REPO", QFileInfo(a[2] + "/../../../..").canonicalFilePath().toUtf8());
    void *lib = dlopen(qPrintable(QFileInfo(a[1]).absoluteFilePath()), RTLD_NOW);  // never closed: blood #2472
    if (!lib) return fprintf(stderr, "%s\n", dlerror()), 1;
    const auto describe = Describe(dlsym(lib, "gm_describe"));
    const auto call = Call(dlsym(lib, "gm_call"));
    const auto job = Job(dlsym(lib, "gm_job"));
    if (!describe || !call || !job) return fprintf(stderr, "the library lacks gm_describe, gm_call or gm_job\n"), 1;
    QByteArray text(256 << 10, '\0');
    text.truncate(std::max<int64_t>(0, describe(reinterpret_cast<uint8_t *>(text.data()), text.size())));
    const QJsonArray bridges = QJsonDocument::fromJson(text).array();
    if (bridges.isEmpty()) return fprintf(stderr, "the library describes no bridge\n"), 1;

    auto engine = std::make_unique<QQmlEngine>();
    QObject::connect(engine.get(), &QQmlEngine::exit, &app, [](int rc) { QCoreApplication::exit(rc); }, Qt::QueuedConnection);
    auto core = std::make_unique<Core>(engine.get(), call, job);
    QQmlContext *ctx = engine->rootContext();
    ctx->setContextProperty("core", core.get());
    ctx->setContextProperty("still", !shot.isEmpty());
    for (const QString &v : with) {
        QQmlComponent c(engine.get(), QUrl::fromLocalFile(QFileInfo(v.section('=', 1)).absoluteFilePath()));
        QObject *o = c.create();
        if (!o) return fprintf(stderr, "%s\n", qPrintable(c.errorString())), 1;
        o->setParent(core.get());
        ctx->setContextProperty(v.section('=', 0, 0), o);
    }
    for (const QJsonValue &d : bridges) {
        if (d["test"].toBool() && !test) continue;
        if (!only.isEmpty() && !only.contains(d["name"].toString())) continue;
        if (!core->add(d.toObject())) return 1;
    }
    core->start();

    // Stage.qml is read from beside the source and placed, by its URL, in the app's QML folder, so it sees Ui and the rest.
    QFile stage(QStringLiteral(STAGE_QML));
    if (!stage.open(QIODevice::ReadOnly)) return fprintf(stderr, "no Stage.qml\n"), 1;
    QQmlComponent c(engine.get());
    c.setData(stage.readAll(), QUrl::fromLocalFile(QFileInfo(a[2]).absoluteFilePath() + "/Stage.qml"));
    auto *win = qobject_cast<QQuickWindow *>(c.createWithInitialProperties({{"width", w}, {"height", h}, {"panel", a[3]}}));
    if (!win) return fprintf(stderr, "%s\n", qPrintable(c.errorString())), 1;
    if (!eval.isEmpty()) {  // through the bridge's QML object, as the panel's own code calls it
        QQmlExpression e(ctx, engine.get(), eval);
        e.evaluate();
        if (e.hasError()) return fprintf(stderr, "%s\n", qPrintable(e.error().toString())), 1;
    }
    if (!click.isEmpty()) QTimer::singleShot(200, win, [&] {
        const QPointF at(click.section(',', 0, 0).toDouble(), click.section(',', 1).toDouble());
        for (const auto type : {QEvent::MouseButtonPress, QEvent::MouseButtonRelease}) {
            QMouseEvent m(type, at, win->mapToGlobal(at), Qt::LeftButton,
                          type == QEvent::MouseButtonPress ? Qt::LeftButton : Qt::NoButton, Qt::NoModifier);
            QCoreApplication::sendEvent(win, &m);
        }
    });
    if (!shot.isEmpty()) QTimer::singleShot(ms, win, [&] { app.exit(win->grabWindow().save(shot) ? 0 : 1); });
    const int rc = app.exec();
    const bool ended = core->close(2000);
    delete win;
    fflush(nullptr);
    if (!ended) {  // a job deaf to the end still runs code of the library: go now, as Python's daemon threads do
        fprintf(stderr, "a job didn't stop; leaving it\n");
        std::_Exit(rc);
    }
    engine.reset();  // before core: QML that still reads a bridge goes first
    core.reset();
    return rc;
}
