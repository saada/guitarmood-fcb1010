// GuitarMood's window without Python: Qt draws the app's own QML, and a Blood library answers it (blood/window).
//
//   guitarmood-host LIB.so QML_DIR Panel.qml [--size WxH] [--shot FILE.png] [--eval JS] [--click X,Y]
//
// The host knows no bridge by name. gm_describe lists each one's properties, signals and slots, and from that a small QML
// object is made per bridge, so the app's QML finds the same names it finds under Python. Each slot is one gm_call.
// "effects" are what a slot asks of the rest of the app; only printed here.
#include <QDir>
#include <QFile>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMouseEvent>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQmlExpression>
#include <QQuickWindow>
#include <QRandomGenerator>
#include <QTimer>
#include <chrono>
#include <cstdio>
#include <dlfcn.h>

using Describe = int64_t (*)(uint8_t *, size_t);
using Call = int64_t (*)(const uint8_t *, size_t, uint8_t *, size_t);

class Core : public QObject {
    Q_OBJECT
public:
    Core(Call call, QString store) : m_call(call), m_store(std::move(store)), m_out(4 << 20, '\0') {}

    // One slot of one bridge: `self` is the bridge's QML object.
    Q_INVOKABLE void call(QObject *self, const QString &bridge, const QString &slot, const QVariantList &args) {
        const qint64 ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                              std::chrono::system_clock::now().time_since_epoch()).count();
        const QJsonObject q{{"bridge", bridge}, {"slot", slot}, {"args", QJsonArray::fromVariantList(args)},
                            {"state", QJsonObject{{"busy", self->property("busy").toString()},
                                                  {"message", self->property("message").toString()}}},
                            {"store", m_store}, {"now", double(ns) / 1e9}, {"ns", QString::number(ns)},
                            {"hex", QString::number(QRandomGenerator::global()->bounded(0x10000), 16).rightJustified(4, '0')}};
        const QByteArray in = QJsonDocument(q).toJson(QJsonDocument::Compact);
        const int64_t n = m_call(reinterpret_cast<const uint8_t *>(in.constData()), in.size(),
                                 reinterpret_cast<uint8_t *>(m_out.data()), m_out.size());
        if (n <= 0) return qWarning("%s.%s: the library returned %lld", qPrintable(bridge), qPrintable(slot), (long long)n);
        const QJsonObject r = QJsonDocument::fromJson(QByteArray::fromRawData(m_out.constData(), n)).object();
        if (r.contains("error")) return qWarning("%s.%s: %s", qPrintable(bridge), qPrintable(slot), qPrintable(r["error"].toString()));
        const QJsonObject props = r["props"].toObject();
        for (auto p = props.begin(); p != props.end(); ++p) self->setProperty(p.key().toUtf8(), p.value().toVariant());
        QMetaObject::invokeMethod(self, "changed");
        for (const QJsonValue &s : r["signals"].toArray())  // every signal carries one value so far
            QMetaObject::invokeMethod(self, s[0].toString().toUtf8().constData(), Q_ARG(QVariant, s[1].toVariant()));
        for (const QJsonValue &e : r["effects"].toArray())
            printf("effect %s %s\n", qPrintable(e[0].toString()), qPrintable(e[1].toString()));
    }

private:
    Call m_call;
    QString m_store;
    QByteArray m_out;
};

// The QML object that stands in for one bridge.
static QByteArray standIn(const QJsonObject &d) {
    QString s = "import QtQml\nQtObject {\n    signal changed()\n";
    const auto props = d["props"].toObject(), sigs = d["signals"].toObject(), slots_ = d["slots"].toObject();
    for (auto p = props.begin(); p != props.end(); ++p)
        s += p.value().isString() ? QString("    property string %1\n").arg(p.key())
                                  : QString("    property var %1: %2\n").arg(p.key(), p.value().isArray() ? "[]" : "({})");
    for (auto g = sigs.begin(); g != sigs.end(); ++g) s += QString("    signal %1(var a)\n").arg(g.key());
    for (auto f = slots_.begin(); f != slots_.end(); ++f)
        s += QString("    function %1(...a) { core.call(this, \"%2\", \"%1\", a.slice(0, %3)) }\n")
                 .arg(f.key(), d["bridge"].toString()).arg(f.value().toInt());
    return (s + "}\n").toUtf8();
}

int main(int argc, char **argv) {
    QGuiApplication app(argc, argv);
    const QStringList a = app.arguments();
    if (a.size() < 4) return fprintf(stderr, "usage: guitarmood-host LIB.so QML_DIR Panel.qml [--size WxH] [--shot PNG] [--eval JS] [--click X,Y]\n"), 2;
    int w = 1200, h = 800;
    QString shot, eval, click;
    for (int i = 4; i + 1 < a.size(); i += 2) {
        if (a[i] == "--size") w = a[i + 1].section('x', 0, 0).toInt(), h = a[i + 1].section('x', 1).toInt();
        else if (a[i] == "--shot") shot = a[i + 1];
        else if (a[i] == "--eval") eval = a[i + 1];
        else if (a[i] == "--click") click = a[i + 1];
    }
    void *lib = dlopen(qPrintable(QFileInfo(a[1]).absoluteFilePath()), RTLD_NOW);  // never closed: blood #2472
    const auto describe = lib ? Describe(dlsym(lib, "gm_describe")) : nullptr;
    const auto call = lib ? Call(dlsym(lib, "gm_call")) : nullptr;
    if (!describe || !call) return fprintf(stderr, "%s\n", dlerror()), 1;

    QByteArray text(64 << 10, '\0');
    text.truncate(std::max<int64_t>(0, describe(reinterpret_cast<uint8_t *>(text.data()), text.size())));
    Core core(call, qEnvironmentVariable("GUITARMOOD_HISTORY", QDir::homePath() + "/.local/state/guitarmood/history"));
    QQmlEngine engine;
    engine.rootContext()->setContextProperty("core", &core);
    engine.rootContext()->setContextProperty("still", !shot.isEmpty());
    const QJsonArray bridges = QJsonDocument::fromJson(text).array();
    for (const QJsonValue &d : bridges) {
        QQmlComponent c(&engine);
        c.setData(standIn(d.toObject()), QUrl::fromLocalFile("/" + d["name"].toString() + ".qml"));
        QObject *o = c.create();
        if (!o) return fprintf(stderr, "%s\n", qPrintable(c.errorString())), 1;
        o->setParent(&engine);
        engine.rootContext()->setContextProperty(d["name"].toString(), o);
        core.call(o, d["bridge"].toString(), "refresh", {});
    }
    if (bridges.isEmpty()) return fprintf(stderr, "the library describes no bridge\n"), 1;

    // Stage.qml is read from beside the source and placed, by its URL, in the app's QML folder, so it sees Ui and the rest.
    QFile stage(QStringLiteral(STAGE_QML));
    if (!stage.open(QIODevice::ReadOnly)) return fprintf(stderr, "no Stage.qml\n"), 1;
    QQmlComponent c(&engine);
    c.setData(stage.readAll(), QUrl::fromLocalFile(QFileInfo(a[2]).absoluteFilePath() + "/Stage.qml"));
    auto *win = qobject_cast<QQuickWindow *>(c.createWithInitialProperties({{"width", w}, {"height", h}, {"panel", a[3]}}));
    if (!win) return fprintf(stderr, "%s\n", qPrintable(c.errorString())), 1;
    if (!eval.isEmpty()) {  // through the bridge's QML object, as the panel's own code calls it
        QQmlExpression e(engine.rootContext(), &engine, eval);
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
    if (!shot.isEmpty()) QTimer::singleShot(700, win, [&] {
        const bool ok = win->grabWindow().save(shot);
        app.exit(ok ? 0 : 1);
    });
    const int rc = app.exec();
    delete win;
    return rc;
}

#include "main.moc"
