import QtQuick
import QtQuick.Layouts
import "words.js" as Words

// LEARN's home (experiments D105, D119): where a game would let you pick your stage, for the owner at the laptop with
// their hands free. The practice stage (LearnStage.qml) takes over as soon as the pedal is in the LEARN bank or a loop plays.
//
//   today     the one big thing: today's plan as a line of stops, and its one action (start, resume, next step); with no plan,
//             the picked Section. The whole plan is a sheet (PlanCard) a click away
//   Sections  a click picks one (its own sound comes with it, D100); the picked one opens up: practice it, its options, its tab
//   Songs     each song's one next action toward its Short, the PIPELINE's next one first with its reason
// Two columns with room, one that scrolls without. Every way out is a signal; Main.qml routes it.
//
//   LearnHome { onGo: a => win.pipelineGo(a); onOpenPage: p => win.push(p); onStage: …; onPlanSheet: … }
Item {
    id: home
    objectName: "learnHome"
    readonly property var s: rig.shorts || ({})
    readonly property var sections: s.sections || []
    readonly property var planSt: s.plan || ({})
    readonly property var plan: planSt.plan && planSt.plan.steps ? planSt.plan : ({ steps: [] })
    readonly property var steps: plan.steps || []
    readonly property bool planGoing: planSt.state === "running" || planSt.state === "paused"
    readonly property bool planned: steps.length > 0 && sections.length > 0
    readonly property var pipe: pipeline ? pipeline.data : ({})
    readonly property var prog: progressView ? progressView.data : ({})
    readonly property var stageV: s.stage || ({})
    property var learnBank: null          // the LEARN bank, from the router's tables (rig.state.modeBanks)
    readonly property bool two: width >= Ui.dp(900) && !Ui.narrow
    readonly property int listMax: Ui.short ? 4 : Ui.level >= 3 ? 9 : 6
    signal go(var action)                 // a PIPELINE action: Main.qml's pipelineGo
    signal openPage(string page)          // options | studio | notes | progress | pipeline
    signal stage()                        // onto the practice stage
    signal planSheet()                    // TODAY'S PLAN, the whole card
    signal phone()

    // the songs and the progress re-read after the page's first frame (D105: the switch shows at once, the
    // numbers follow a frame later if anything changed)
    function reread() { if (visible) { if (pipeline) pipeline.refresh(); if (progressView) progressView.refresh() } }
    onVisibleChanged: if (visible) Qt.callLater(reread)

    property real nowS: Date.now() / 1000
    Timer { interval: 1000; repeat: true; running: home.visible && !!home.planSt.counting; onTriggered: home.nowS = Date.now() / 1000 }
    readonly property string leftText: {
        if (!planGoing) return ""
        const l = planSt.counting && planSt.ends_at ? planSt.ends_at - nowS : planSt.left_s
        return l === null || l === undefined ? "" : l <= 0 ? "Time's up" : Words.clock(l) + " left"
    }
    readonly property string todayLine: {
        const st = planSt.state
        if (planGoing) return Words.say((steps[planSt.step] || {}).title) + (st === "paused" ? ", paused" : "")
        if (st === "done") return "Done for today, " + Words.minutes(planSt.played)
        if (st === "stopped") return "Stopped after " + Words.minutes(planSt.played)
        if (!steps.length) return plan.note || "Add a song and mark a Section to practice"
        return Words.minutes(plan.minutes) + " on " + (plan.main_name || "your Section")
    }
    function hueOf(kind) {  // PipelinePanel's tones
        return ({ film: "red", plan: "cyan", practise: "cyan", studio: "yellow", backing: "yellow", render: "magenta",
                  preview: "magenta", url: "green", wait: "neutral" })[kind] || "accent"
    }
    // each Section's best clean speed (progress.py), by its id
    readonly property var cleanAt: {
        const m = {}
        for (const x of prog.sections || []) if (x.best_clean) m[x.id] = x.best_clean.pct
        return m
    }
    // the first ones, and always the picked one
    readonly property var shownSections: {
        const l = sections.slice(0, listMax), cur = sections.find(x => x.id === s.current)
        if (cur && !l.some(x => x.id === cur.id)) l[l.length - 1] = cur
        return l
    }
    readonly property var nextUp: pipe.next || null
    readonly property var shownSongs: {  // the PIPELINE's next one first, with its reason
        const all = pipe.songs || [], n = nextUp ? all.find(x => x.id === nextUp.song) : null
        return (n ? [n].concat(all.filter(x => x !== n)) : all).slice(0, listMax)
    }

    component ListHead: RowLayout {  // a list's name and the way to all of it
        id: head
        property string title: ""
        property string link: ""
        default property alias more: extra.data
        signal linked()
        Layout.fillWidth: true
        spacing: Ui.gapS
        UiText { Layout.fillWidth: true; role: "title"; text: head.title }
        RowLayout { id: extra; spacing: Ui.gapS }
        UiButton { visible: head.link !== ""; size: "s"; text: head.link; onClicked: head.linked() }
    }

    UiScroll {
        anchors.fill: parent

        Rectangle {  // ------------------------------------------------ today
            objectName: "todayCard"
            FxEnter { order: 0 }
            Layout.fillWidth: true
            implicitHeight: hero.implicitHeight + 2 * hero.anchors.margins
            radius: Ui.radiusL
            color: Ui.c.darker_background
            clip: true
            FxBackdrop { anchors.fill: parent; hue: Ui.c.cyan; energy: home.planGoing ? 1 : 0.35 }
            ColumnLayout {
                id: hero
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.short || Ui.narrow ? Ui.gapM : Ui.gapXl }
                spacing: Ui.gapL
                UiRow {
                    Layout.fillWidth: true
                    stackBelow: Ui.dp(560)
                    columnSpacing: Ui.gapL
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        UiText { Layout.fillWidth: true; role: Ui.short || Ui.narrow ? "title" : "headline"; wrapMode: Text.WordWrap; maximumLineCount: 2; text: home.todayLine }
                        UiText { visible: text !== ""; role: "title"; color: home.planSt.up ? Ui.c.yellow : Ui.c.cyan; text: home.leftText }
                    }
                    UiButton { visible: home.planned; text: "See the plan"; onClicked: home.planSheet() }
                    UiButton {  // the plan's one action
                        objectName: "todayGo"
                        readonly property string st: home.planSt.state || ""
                        visible: home.planned && (home.planGoing || st === "ready")
                        Layout.preferredWidth: Math.max(implicitWidth, Ui.dp(200))
                        size: "l"; primary: true; tone: "cyan"
                        icon: st === "running" ? "arrow-right" : "play"
                        text: st === "running" ? "Next step" : st === "paused" ? "Resume" : "Start"
                        onClicked: {
                            if (st === "running") rig.shortsAction("plan", "next")
                            else if (st === "paused") rig.shortsAction("plan", "resume")
                            else { rig.shortsAction("plan", "start"); home.stage() }
                        }
                    }
                    UiButton {  // nothing to plan yet: the first step
                        visible: home.sections.length === 0
                        size: "l"; text: "Add a song"; icon: "plus"; primary: true; tone: "cyan"
                        onClicked: home.openPage("studio")
                    }
                }
                LearnQuest { Layout.fillWidth: true; visible: home.planned && !Ui.short; steps: home.steps; states: home.planSt.states || [] }
            }
        }

        GridLayout {
            Layout.fillWidth: true
            Layout.topMargin: Ui.gapS
            columns: home.two ? 2 : 1
            columnSpacing: Ui.gapXl
            rowSpacing: Ui.gapL

            ColumnLayout {  // ------------------------------------------------ the Sections: pick your stage
                objectName: "sectionsCard"
                visible: home.sections.length > 0
                FxEnter { order: 1 }
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: Ui.gapXs
                ListHead {
                    title: "Sections"
                    link: home.sections.length > home.listMax ? "Show all " + home.sections.length : ""
                    onLinked: home.openPage("options")
                }
                Repeater {
                    model: home.shownSections
                    Rectangle {
                        id: secRow
                        required property var modelData
                        readonly property bool current: modelData.id === home.s.current
                        readonly property string clean: home.cleanAt[modelData.id] || ""
                        Layout.fillWidth: true
                        implicitHeight: secCol.implicitHeight + (current ? 2 * Ui.gapM : Ui.gapS)
                        radius: Ui.radiusM
                        color: current ? Qt.tint(Ui.c.darker_background, Qt.alpha(Ui.c.cyan, 0.2)) : secHit.containsMouse ? Ui.c.lighter_background : Ui.c.darker_background
                        MouseArea { id: secHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !secRow.current
                                    Accessible.role: Accessible.Button; Accessible.name: "Pick " + secRow.modelData.name
                                    onClicked: rig.shortsAction("select", secRow.modelData.id) }
                        ColumnLayout {
                            id: secCol
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                            spacing: Ui.gapS
                            RowLayout {
                                Layout.fillWidth: true
                                Layout.minimumHeight: Ui.touch - Ui.gapS
                                spacing: Ui.gapM
                                UiText { Layout.fillWidth: true; role: secRow.current ? "title" : "bodyLarge"; text: secRow.modelData.name
                                         color: secRow.current ? Ui.c.bright_foreground : Ui.c.foreground }
                                UiText { visible: secRow.clean !== ""; elide: Text.ElideNone; role: "body"; color: Ui.c.green; text: "clean at " + secRow.clean }
                            }
                            Flow {  // the picked one's own actions
                                Layout.fillWidth: true
                                visible: secRow.current
                                spacing: Ui.gapS
                                UiButton {
                                    objectName: "toStage"
                                    icon: "play"; tone: "cyan"; primary: !home.planned && home.sections.length > 0
                                    text: "Practice" + (home.stageV.speed ? " at " + home.stageV.speed + " %" : "")
                                    onClicked: home.stage()
                                }
                                UiButton { text: "Options"; hint: "S"; onClicked: home.openPage("options") }
                                UiButton { text: "Tab"; hint: "N"; onClicked: home.openPage("notes") }
                            }
                        }
                    }
                }
            }

            ColumnLayout {  // ------------------------------------------------ the songs, each toward its Short
                objectName: "songsCard"
                FxEnter { order: 2 }
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: Ui.gapXs
                ListHead {
                    title: "Songs"
                    link: home.shownSongs.length ? "Show all" : ""
                    onLinked: home.openPage("pipeline")
                    UiButton { visible: home.sections.length > 0; size: "s"; text: "Add a song"; onClicked: home.openPage("studio") }
                }
                UiText { visible: home.shownSongs.length === 0; Layout.fillWidth: true; wrapMode: Text.WordWrap
                         text: "Each song you add shows up here with its next step, up to a finished Short." }
                Repeater {
                    model: home.shownSongs
                    Rectangle {
                        id: songRow
                        required property var modelData
                        required property int index
                        readonly property var nx: modelData.next || ({})
                        readonly property bool first: index === 0 && !!home.nextUp && home.nextUp.song === modelData.id
                        objectName: first ? "nextUpCard" : ""
                        Layout.fillWidth: true
                        implicitHeight: songLine.implicitHeight + Ui.gapS
                        radius: Ui.radiusM
                        color: songHit.containsMouse ? Ui.c.lighter_background : Ui.c.darker_background
                        MouseArea { id: songHit; anchors.fill: parent; enabled: !!songRow.nx.enabled; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    Accessible.role: Accessible.Button; Accessible.name: Words.say(songRow.nx.label) + ": " + songRow.modelData.title
                                    onClicked: home.go(songRow.nx) }
                        RowLayout {
                            id: songLine
                            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapXs; rightMargin: Ui.gapM }
                            spacing: Ui.gapM
                            Rectangle {  // the cover, or the title's first letters
                                Layout.preferredWidth: Math.max(Ui.touch, Ui.dp(songRow.first ? 56 : 40)); Layout.preferredHeight: Layout.preferredWidth
                                radius: Ui.radiusS
                                color: Ui.c.background
                                clip: true
                                Image { anchors.fill: parent; source: songRow.modelData.cover || ""; fillMode: Image.PreserveAspectCrop
                                        asynchronous: true; sourceSize.width: 128; visible: status === Image.Ready }
                                UiText { anchors.centerIn: parent; visible: !songRow.modelData.cover; role: "bodyLarge"; font.bold: true; color: Ui.c.dark_foreground; elide: Text.ElideNone
                                         text: String(songRow.modelData.title || "").split(" ").filter(w => w.length).slice(0, 2).map(w => w[0].toUpperCase()).join("") }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground; text: songRow.modelData.title }
                                UiText { Layout.fillWidth: true; role: "body"; wrapMode: songRow.first ? Text.WordWrap : Text.NoWrap; maximumLineCount: songRow.first ? 2 : 1
                                         text: songRow.first ? home.nextUp.why || "" : (songRow.modelData.artist || "").replace(/\s*[-–]\s*Topic$/, "") }
                            }
                            UiText { Layout.maximumWidth: songLine.width * 0.42; horizontalAlignment: Text.AlignRight; font.bold: true
                                     opacity: songRow.nx.enabled ? 1 : 0.7
                                     text: Words.say(songRow.nx.label); color: songRow.nx.enabled ? Ui.tone(home.hueOf(songRow.nx.kind)) : Ui.c.foreground }
                            UiIcon { visible: !!songRow.nx.enabled; name: "arrow-right"; size: Ui.bodyLarge; color: Ui.tone(home.hueOf(songRow.nx.kind)) }
                        }
                    }
                }
            }
        }
        Flow {  // the rest of LEARN, a step away
            Layout.fillWidth: true
            Layout.topMargin: Ui.gapS
            spacing: Ui.gapS
            UiButton { objectName: "progressCard"; hint: "P"
                       text: "Progress" + ((home.prog.totals || {}).week_minutes ? ": " + Words.minutes(home.prog.totals.week_minutes) + " this week" : "")
                       onClicked: home.openPage("progress") }
            UiButton { icon: "phone"; text: remote && remote.state.on ? "Phone remote is on" : "Phone remote"
                       checked: !!(remote && remote.state.on); tone: checked ? "good" : "neutral"; onClicked: home.phone() }
        }
    }
}
