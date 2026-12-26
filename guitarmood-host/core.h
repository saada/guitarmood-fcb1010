// The meeting point of Qt and the Blood library: one QML object per bridge, one gm_call per slot, one thread per job.
// The contract with the library is in docs/blood-bridges.md. Everything here runs on the Qt thread but Jobs' threads.
#pragma once
#include <QElapsedTimer>
#include <QJSEngine>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QMetaMethod>
#include <QPointer>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QRandomGenerator>
#include <QTimer>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <deque>
#include <memory>
#include <mutex>
#include <thread>

struct JobHost {  // what a job in Blood is given (window.JobHost)
    void *ctx;
    int32_t (*post)(void *ctx, const uint8_t *text, size_t len);  // [slot, args..] for the Qt thread. 0: stop
    int32_t (*wait)(void *ctx, uint32_t ms);                      // sleep, cut short by the end. 0: stop
};
using Describe = int64_t (*)(uint8_t *, size_t);
using Call = int32_t (*)(const uint8_t *, size_t, const uint8_t *, size_t, uint8_t *, size_t, uint8_t *, size_t, int64_t *, size_t);
using Job = int32_t (*)(const uint8_t *, size_t, const JobHost *);

inline const uint8_t *bytes(const QByteArray &b) { return reinterpret_cast<const uint8_t *>(b.constData()); }

class Core : public QObject {
    Q_OBJECT
    // Shared with every job's thread, and alive as long as the last of them.
    struct Life {
        std::mutex m;
        std::condition_variable cv;
        bool stop = false;
        int running = 0;
        std::deque<std::pair<QString, QJsonArray>> inbox;  // posts the Qt thread hasn't read
        bool woken = false;                                // it knows there are some
        Core *core;
    };
    struct Thread {
        std::shared_ptr<Life> life;
        QString bridge;
    };
    struct Bridge {
        QJsonObject about;
        QPointer<QObject> self;
        QByteArray state;
        QHash<QString, QTimer *> timers;
    };

public:
    Core(QQmlEngine *engine, Call call, Job job) : m_engine(engine), m_call(call), m_job(job), m_life(std::make_shared<Life>()) {
        m_life->core = this;
        m_mono.start();
    }

    bool add(const QJsonObject &about) {
        const QString name = about["name"].toString();
        QQmlComponent c(m_engine);
        c.setData(standIn(about), QUrl::fromLocalFile("/" + name + ".qml"));
        QObject *o = c.create();
        if (!o) return fprintf(stderr, "%s\n", qPrintable(c.errorString())), false;
        o->setParent(this);
        m_bridges.insert(name, Bridge{about, o, {}, {}});
        m_order << name;
        m_engine->rootContext()->setContextProperty(name, o);
        return true;
    }

    // Once every bridge is there: they hear each other, then each is asked for its first properties.
    void start() {
        for (const QString &name : m_order) {
            QVariantMap others;
            const auto listens = m_bridges[name].about["listens"].toObject();
            for (auto l = listens.begin(); l != listens.end(); ++l) {
                const QString other = l.key().section('.', 0, 0);
                if (QObject *o = object(other)) others.insert(other, QVariant::fromValue(o));
            }
            m_bridges[name].self->setProperty("others", others);
        }
        for (const QString &name : m_order) call(name, "start", {});
    }

    // One slot. -> what it returns.
    Q_INVOKABLE QVariant call(const QString &name, const QString &slot, const QVariantList &args) {
        if (m_closed || !m_bridges.contains(name)) return {};
        Bridge &b = m_bridges[name];
        const QByteArray in = QJsonDocument(request(b, slot, QJsonArray::fromVariantList(args))).toJson(QJsonDocument::Compact);
        // Not a member: a slot can lead to another before it returns.
        thread_local QByteArray scratch(CAP * 2, Qt::Uninitialized);
        int64_t lens[2] = {0, 0};
        auto *out = reinterpret_cast<uint8_t *>(scratch.data());
        if (m_call(bytes(in), in.size(), bytes(b.state), b.state.size(), out, CAP, out + CAP, CAP, lens, 2) != 1) {
            qWarning("%s.%s: the library trapped or its answer was too big (%lld and %lld bytes); its state is as before",
                     qPrintable(name), qPrintable(slot), (long long)lens[0], (long long)lens[1]);
            return {};
        }
        const QJsonObject r = QJsonDocument::fromJson(QByteArray(scratch.constData(), lens[0])).object();
        if (r.contains("error")) {
            qWarning("%s.%s: %s", qPrintable(name), qPrintable(slot), qPrintable(r["error"].toString()));
            return {};
        }
        b.state = QByteArray(scratch.constData() + CAP, lens[1]);
        apply(name, r);
        return r["result"].toVariant();
    }

    // Jobs are told to stop and given `ms` to do it. -> false when one is still running: leave without unwinding.
    bool close(int ms) {
        for (const QString &name : m_order)
            if (m_bridges[name].about["slots"].toObject().contains("shutdown")) call(name, "shutdown", {});
        m_closed = true;
        for (Bridge &b : m_bridges) for (QTimer *t : b.timers) t->stop();
        std::unique_lock l(m_life->m);
        m_life->stop = true;
        m_life->cv.notify_all();
        return m_life->cv.wait_for(l, std::chrono::milliseconds(ms), [&] { return m_life->running == 0; });
    }

private:
    static constexpr qsizetype CAP = 8 << 20;

    QObject *object(const QString &name) const {
        return m_engine->rootContext()->contextProperty(name).value<QObject *>();
    }

    static bool speaks(const QObject *o, const QByteArray &name) {
        for (int i = 0; i < o->metaObject()->methodCount(); ++i) if (o->metaObject()->method(i).name() == name) return true;
        return false;
    }

    static QJsonValue json(QVariant v) {
        if (v.metaType() == QMetaType::fromType<QJSValue>()) v = v.value<QJSValue>().toVariant();
        return QJsonValue::fromVariant(v);
    }

    QJsonObject request(const Bridge &b, const QString &slot, const QJsonArray &args) const {
        const qint64 ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                              std::chrono::system_clock::now().time_since_epoch()).count();
        QJsonObject read;
        for (const QJsonValue &r : b.about["reads"].toArray()) {
            const QString path = r.toString();
            const QObject *o = object(path.section('.', 0, 0));
            const QVariant v = o ? o->property(path.section('.', 1).toUtf8().constData()) : QVariant();
            if (v.isValid()) read.insert(path, json(v));
            else if (o && speaks(o, path.section('.', 1).toUtf8())) read.insert(path, true);  // a signal or a slot: that it's there
        }
        return {{"bridge", b.about["bridge"]}, {"slot", slot}, {"args", args}, {"read", read}, {"now", double(ns) / 1e9},
                {"ns", QString::number(ns)}, {"mono", double(m_mono.nsecsElapsed()) / 1e9},
                {"hex", QString::number(QRandomGenerator::global()->bounded(0x10000), 16).rightJustified(4, '0')}};
    }

    void apply(const QString &name, const QJsonObject &r) {
        QPointer<QObject> self = m_bridges[name].self;
        const QJsonObject props = r["props"].toObject(), timers = r["timers"].toObject();
        for (auto t = timers.begin(); t != timers.end(); ++t) timer(name, t.key(), t.value().toInt());
        for (auto p = props.begin(); p != props.end(); ++p) self->setProperty(p.key().toUtf8().constData(), p.value().toVariant());
        if (!props.isEmpty()) QMetaObject::invokeMethod(self, "changed");
        for (const QJsonValue &s : r["signals"].toArray()) invoke(self, s[0].toString(), s.toArray());
        for (const QJsonValue &e : r["effects"].toArray()) {
            const QString path = e[0].toString();
            if (QObject *o = object(path.section('.', 0, 0))) invoke(o, path.section('.', 1), e.toArray());
            else printf("effect %s\n", QJsonDocument(e.toArray()).toJson(QJsonDocument::Compact).constData());
        }
        for (const QJsonValue &j : r["jobs"].toArray()) run(name, j.toObject());
    }

    // A signal or a function of any QObject, with however many arguments: list[1..].
    void invoke(QObject *o, const QString &what, const QJsonArray &list) {
        QJSEngine::setObjectOwnership(o, QJSEngine::CppOwnership);
        QJSValue self = m_engine->newQObject(o), f = self.property(what);
        if (!f.isCallable()) return qWarning("no %s to call", qPrintable(what));
        QJSValueList args;
        for (qsizetype i = 1; i < list.size(); ++i) args << m_engine->toScriptValue(list[i].toVariant());
        const QJSValue r = f.callWithInstance(self, args);
        if (r.isError()) qWarning("%s: %s", qPrintable(what), qPrintable(r.toString()));
    }

    void timer(const QString &name, const QString &slot, int ms) {  // 0 stops it
        QTimer *&t = m_bridges[name].timers[slot];
        if (!t) {
            t = new QTimer(this);
            connect(t, &QTimer::timeout, this, [=, this] { call(name, slot, {}); });
        }
        if (ms <= 0) t->stop();
        else if (!t->isActive() || t->interval() != ms) t->start(ms);
    }

    void run(const QString &name, const QJsonObject &job) {
        auto t = std::make_unique<Thread>(Thread{m_life, name});
        const QByteArray in = QJsonDocument(QJsonObject{{"bridge", m_bridges[name].about["bridge"]}, {"job", job["job"]},
                                                        {"args", job["args"]}}).toJson(QJsonDocument::Compact);
        { std::lock_guard l(m_life->m); m_life->running++; }
        std::thread([f = m_job, in, t = std::move(t), what = job["job"].toString()] {
            const JobHost h{t.get(), &post, &wait};
            const bool ok = f(bytes(in), in.size(), &h) == 1;
            if (!ok) send(*t, QJsonArray{"jobFailed", what});  // it trapped: the bridge hears so
            std::lock_guard l(t->life->m);
            t->life->running--;
            t->life->cv.notify_all();
        }).detach();
    }

    // From a job's thread. Under the lock, so close() never lets a message out after it. A job that posts faster than the
    // window can read waits here: posting each one to Qt instead starved its timers for good.
    static int32_t send(Thread &t, const QJsonArray &m) {
        Life &life = *t.life;
        std::unique_lock l(life.m);
        life.cv.wait(l, [&] { return life.stop || life.inbox.size() < 256; });
        if (life.stop) return 0;
        life.inbox.emplace_back(t.bridge, m);
        if (!life.woken) {
            life.woken = true;
            QMetaObject::invokeMethod(life.core, &Core::readInbox, Qt::QueuedConnection);
        }
        return 1;
    }
    void readInbox() {
        std::deque<std::pair<QString, QJsonArray>> now;
        {
            std::lock_guard l(m_life->m);
            now.swap(m_life->inbox);
            m_life->woken = !now.empty();
            m_life->cv.notify_all();
        }
        if (now.empty()) return;
        for (const auto &[name, m] : now) call(name, m[0].toString(), rest(m));
        QTimer::singleShot(1, this, &Core::readInbox);  // not 0: that is a posted event again
    }
    static QVariantList rest(const QJsonArray &m) {
        QVariantList v = m.toVariantList();
        v.removeFirst();
        return v;
    }
    static int32_t post(void *ctx, const uint8_t *text, size_t len) {
        return send(*static_cast<Thread *>(ctx), QJsonDocument::fromJson(QByteArray(reinterpret_cast<const char *>(text), len)).array());
    }
    static int32_t wait(void *ctx, uint32_t ms) {
        Life &life = *static_cast<Thread *>(ctx)->life;
        std::unique_lock l(life.m);
        return !life.cv.wait_for(l, std::chrono::milliseconds(ms), [&] { return life.stop; });
    }

    // The QML object that stands in for one bridge: its names, and nothing of what they do.
    static QByteArray standIn(const QJsonObject &d) {
        const QString name = d["name"].toString();
        const auto props = d["props"].toObject(), sigs = d["signals"].toObject(), slots_ = d["slots"].toObject(),
                   listens = d["listens"].toObject();
        QString s = "import QtQml\nQtObject {\n    id: me\n    property var others: ({})\n";
        if (!sigs.contains("changed")) s += "    signal changed()\n";
        for (auto p = props.begin(); p != props.end(); ++p) {
            const QString type = p.value().isString() ? "string" : p.value().isBool() ? "bool" : p.value().isDouble() ? "real" : "var";
            s += QString("    property %1 %2: %3\n").arg(type, p.key(),
                     QString::fromUtf8(QJsonDocument(QJsonArray{p.value()}).toJson(QJsonDocument::Compact)) + "[0]");
        }
        for (auto g = sigs.begin(); g != sigs.end(); ++g) {
            QStringList a;
            for (int i = 0; i < g.value().toInt(); ++i) a << QString("var a%1").arg(i);
            s += QString("    signal %1(%2)\n").arg(g.key(), a.join(", "));
        }
        const auto slot = [&](const QString &fn, const QString &to, int n) {
            QStringList a;
            for (int i = 0; i < n; ++i) a << QString("a%1").arg(i);
            return QString("function %1(%2) { return core.call(\"%3\", \"%4\", [%2]) }\n").arg(fn, a.join(", "), name, to);
        };
        for (auto f = slots_.begin(); f != slots_.end(); ++f) s += "    " + slot(f.key(), f.key(), f.value().toInt());
        int k = 0;
        for (auto l = listens.begin(); l != listens.end(); ++l) {  // "live.noteJudged": ["judged", 1]
            const QString sig = l.key().section('.', 1);
            s += QString("    property Connections c%1: Connections { target: me.others[\"%2\"] || null; ignoreUnknownSignals: true\n        ")
                     .arg(k++).arg(l.key().section('.', 0, 0))
                 + slot("on" + sig.left(1).toUpper() + sig.mid(1), l.value()[0].toString(), l.value()[1].toInt()) + "    }\n";
        }
        return (s + "}\n").toUtf8();
    }

    QQmlEngine *m_engine;
    Call m_call;
    Job m_job;
    std::shared_ptr<Life> m_life;
    QElapsedTimer m_mono;
    QHash<QString, Bridge> m_bridges;
    QStringList m_order;
    bool m_closed = false;
};
