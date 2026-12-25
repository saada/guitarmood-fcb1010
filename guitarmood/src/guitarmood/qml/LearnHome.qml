import QtQuick
import QtQuick.Layouts

// LEARN's home (experiments D105): what used to be four panels stacked on SHORTS (TODAY'S PLAN, PIPELINE,
// PROGRESS and the Section list), on one page, for the owner at the laptop with their hands free. The
// practice stage (LearnStage.qml) takes over as soon as the pedal is in the LEARN bank or a loop plays.
//
//   TODAY     the plan's line, its steps as chips, its one action (START, RESUME, NEXT STEP) and the
//             pedal's way in; the whole plan is a sheet (PlanCard) a click away
//   NEXT UP   the PIPELINE's one thing to do now, with its button
//   PRACTICE  the Section that's loaded, its speed and best, and the way onto the stage
//   SECTIONS  the library, the current one lit: a click picks it (its own sound comes with it, D100)
//   SONGS     each song's stage and its one next action (the PIPELINE's cards, short)
//   PROGRESS  the streak, this week's minutes and the passes; the charts are a page away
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
    readonly property var pipe: pipeline ? pipeline.data : ({})
    readonly property var songs: pipe.songs || []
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
    function leftText() {
        if (!planGoing) return ""
        var l = planSt.counting && planSt.ends_at ? planSt.ends_at - nowS : planSt.left_s
        if (l === null || l === undefined) return ""
        l = Math.max(0, Math.round(l))
        return l <= 0 ? "time's up" : Math.floor(l / 60) + ":" + String(l % 60).padStart(2, "0") + " left"
    }
    readonly property string todayLine: {
        var st = planSt.state
        if (st === "running" || st === "paused") {
            var cur = steps[planSt.step] || {}
            return "Step " + (planSt.step + 1) + " of " + steps.length + " · " + (st === "paused" ? "paused" : cur.title || "")
        }
        if (st === "done") return "Done for today · " + Math.round(planSt.played || 0) + " min"
        if (st === "stopped") return "Stopped · " + Math.round(planSt.played || 0) + " min so far"
        if (!steps.length) return plan.note || "No plan yet: add a song and mark a Section"
        return "About " + Math.round(plan.minutes || 0) + " min on " + (plan.main_name || "your Section")
    }
    function secs(x) { return x >= 60 ? Math.floor(x / 60) + ":" + String(Math.round(x % 60)).padStart(2, "0") : Math.round(x) + " s" }
    function mins(m) { return m >= 90 ? (Math.round(m / 6) / 10) + " h" : Math.round(m || 0) + " min" }
    function hueOf(kind) {  // PipelinePanel's tones
        return ({ film: "red", plan: "cyan", practise: "cyan", studio: "yellow", backing: "yellow", render: "magenta",
                  preview: "magenta", url: "green", wait: "selection" })[kind] || "accent"
    }
    readonly property var currentBest: {
        var secs = prog.sections || []
        for (var i = 0; i < secs.length; i++) if (secs[i].id === s.current) return secs[i]
        return null
    }

    component Card: Rectangle {  // a titled card: its CAPS title, a link on the right, its body under
        id: card
        property string title: ""
        property string link: ""
        property string tone: "selection"
        default property alias body: cardBody.data
        signal linked()
        Layout.fillWidth: true
        implicitHeight: cardCol.implicitHeight + 2 * Ui.gapM
        radius: Ui.radiusM
        color: Ui.c.darker_background
        border.width: Ui.line
        border.color: tone === "selection" ? Ui.c.selection : Ui.tone(tone)
        ColumnLayout {
            id: cardCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: Ui.gapM }
            spacing: Ui.gapS
            RowLayout {
                Layout.fillWidth: true
                spacing: Ui.gapS
                UiText { Layout.fillWidth: true; role: "label"; text: card.title; font.letterSpacing: Ui.tracking
                         color: card.tone === "selection" ? Ui.c.dark_foreground : Ui.tone(card.tone) }
                UiButton { visible: card.link !== ""; size: "s"; text: card.link; onClicked: card.linked() }
            }
            ColumnLayout { id: cardBody; Layout.fillWidth: true; spacing: Ui.gapS }
        }
    }

    UiScroll {
        anchors.fill: parent

        GridLayout {
            Layout.fillWidth: true
            columns: home.two ? 2 : 1
            columnSpacing: Ui.gapL
            rowSpacing: Ui.gapM

            ColumnLayout {  // ------------------------------------------------ the left column: today, next, practice, Sections
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: Ui.gapM

                Card {
                    objectName: "todayCard"
                    title: "TODAY"
                    tone: home.planGoing ? "cyan" : "selection"
                    link: home.steps.length ? "THE PLAN" : ""
                    onLinked: home.planSheet()
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapM
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiText { Layout.fillWidth: true; role: "title"; font.bold: true; color: Ui.c.bright_foreground
                                     wrapMode: Text.WordWrap; maximumLineCount: 2; text: home.todayLine }
                            UiText { Layout.fillWidth: true; visible: text !== ""; role: "bodyLarge"; color: home.planSt.up ? Ui.c.yellow : Ui.c.cyan
                                     text: home.leftText() }
                        }
                        UiButton {  // the plan's one action
                            objectName: "todayGo"
                            visible: home.steps.length > 0 && home.sections.length > 0
                            Layout.maximumWidth: Ui.dp(260)
                            size: "l"; primary: true; tone: "cyan"
                            text: home.planSt.state === "running" ? "NEXT STEP" : home.planSt.state === "paused" ? "▶ RESUME"
                                : home.planSt.state === "ready" ? "▶ START" : "SUMMARY"
                            onClicked: {
                                var st = home.planSt.state
                                if (st === "running") rig.shortsAction("plan", "next")
                                else if (st === "paused") rig.shortsAction("plan", "resume")
                                else if (st === "ready") { rig.shortsAction("plan", "start"); home.stage() }
                                else home.planSheet()
                            }
                        }
                    }
                    Flow {  // the steps, as chips: done ✓, now ▶, to come numbered
                        Layout.fillWidth: true
                        visible: home.steps.length > 0
                        spacing: Ui.gapXs
                        Repeater {
                            model: home.steps
                            UiChip {
                                required property var modelData
                                required property int index
                                readonly property string state_: (home.planSt.states || [])[index] || "todo"
                                size: "s"
                                text: (state_ === "done" ? "✓ " : state_ === "now" ? "▶ " : (index + 1) + " ")
                                      + modelData.title + (modelData.minutes && !modelData.take ? " · " + Math.round(modelData.minutes) + "′" : "")
                                tone: state_ === "now" ? "cyan" : state_ === "done" ? "good" : "neutral"
                                checked: state_ === "now"
                                opacity: state_ === "skipped" ? 0.55 : 1
                                width: Math.min(implicitWidth, parent ? parent.width : implicitWidth)
                            }
                        }
                    }
                    UiText {
                        Layout.fillWidth: true
                        visible: home.steps.length > 0 && home.learnBank !== null && home.learnBank !== undefined
                        role: "caption"
                        wrapMode: Text.WordWrap
                        text: "Or from the pedal: bank " + home.learnBank + ", SW1 starts or resumes it, SW5 is the next step."
                    }
                    UiButton {  // nothing to plan yet: the first step
                        visible: home.sections.length === 0
                        text: "ADD A SONG IN STUDIO"; primary: true; tone: "yellow"
                        onClicked: home.openPage("studio")
                    }
                }

                Card {  // the PIPELINE's one thing to do now
                    objectName: "nextUpCard"
                    visible: !!home.pipe.next
                    title: "NEXT UP"
                    tone: home.hueOf((home.pipe.next || {}).kind)
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapM
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiText { Layout.fillWidth: true; role: "bodyLarge"; font.bold: true; color: Ui.c.bright_foreground
                                     text: (home.pipe.next || {}).title || "" }
                            UiText { Layout.fillWidth: true; role: "caption"; wrapMode: Text.WordWrap; maximumLineCount: 2
                                     text: (home.pipe.next || {}).why || "" }
                        }
                        UiButton {
                            readonly property var nx: home.pipe.next || ({})
                            Layout.maximumWidth: Ui.dp(240)
                            primary: true; tone: home.hueOf(nx.kind)
                            enabled: nx.enabled !== false
                            text: nx.label || ""
                            onClicked: home.go(nx)
                        }
                    }
                }

                Card {  // the Section on the stand, and the way onto the stage
                    objectName: "practiseCard"
                    title: "PRACTICE"
                    visible: home.sections.length > 0
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: Ui.gapM
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 0
                            UiStageText {
                                Layout.fillWidth: true; Layout.preferredWidth: 1
                                max: Math.round(Ui.stage * 0.7); min: Ui.bodyLarge
                                text: home.s.name || "No Section picked"
                                color: home.s.name ? Ui.c.bright_foreground : Ui.c.foreground
                            }
                            UiText {
                                Layout.fillWidth: true
                                role: "body"
                                text: [home.stageV.speed ? home.stageV.speed + " % speed" : "",
                                       home.currentBest && home.currentBest.best_clean ? "clean at " + home.currentBest.best_clean.pct
                                       : home.currentBest && home.currentBest.best_score ? "best " + home.currentBest.best_score.score + " at " + home.currentBest.best_score.pct : "",
                                       home.stageV.where && home.stageV.where !== "whole Section" ? home.stageV.where : ""].filter(x => x).join(" · ")
                            }
                        }
                        UiButton {
                            objectName: "toStage"
                            Layout.maximumWidth: Ui.dp(260)
                            size: "l"; primary: true; tone: "cyan"
                            text: "▶ PRACTICE"
                            onClicked: home.stage()
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        spacing: Ui.gapS
                        UiButton { size: "s"; text: "PRACTICE OPTIONS"; hint: "S"; onClicked: home.openPage("options") }
                        UiButton { size: "s"; text: "TAB"; hint: "N"; tone: "info"; onClicked: home.openPage("notes") }
                        UiButton { size: "s"; text: "STUDIO"; hint: "⇧S"; tone: "warn"; onClicked: home.openPage("studio") }
                        UiButton { size: "s"; text: remote && remote.state.on ? "PHONE · ON" : "PHONE"; tone: "good"
                                   checked: !!(remote && remote.state.on); onClicked: home.phone() }
                    }
                }

                Card {  // the Section library: a click picks one
                    objectName: "sectionsCard"
                    title: "SECTIONS · " + home.sections.length
                    link: home.sections.length > home.listMax ? "ALL " + home.sections.length : ""
                    visible: home.sections.length > 0
                    onLinked: home.openPage("options")
                    Repeater {
                        model: home.sections.slice(0, home.listMax)
                        Rectangle {
                            id: secRow
                            required property var modelData
                            readonly property bool current: modelData.id === home.s.current
                            Layout.fillWidth: true
                            implicitHeight: Math.max(Ui.touch, secLine.implicitHeight + Ui.gapS)
                            radius: Ui.radiusS
                            color: current ? Qt.alpha(Ui.c.cyan, 0.18) : secHit.containsMouse ? Ui.c.lighter_background : "transparent"
                            border.width: Ui.line
                            border.color: current ? Ui.c.cyan : Ui.c.selection
                            RowLayout {
                                id: secLine
                                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: Ui.gapM; rightMargin: Ui.gapM }
                                spacing: Ui.gapM
                                UiText { Layout.fillWidth: true; role: "bodyLarge"; text: secRow.modelData.name; font.bold: secRow.current
                                         color: secRow.current ? Ui.c.bright_foreground : Ui.c.foreground }
                                UiText { elide: Text.ElideNone; role: "caption"; text: home.secs(secRow.modelData.seconds) }
                            }
                            MouseArea { id: secHit; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: rig.shortsAction("select", secRow.modelData.id) }
                        }
                    }
                }
            }

            ColumnLayout {  // ------------------------------------------------ the right column: songs, progress
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: Ui.gapM

                Card {  // every song toward its Short: the PIPELINE, short
                    objectName: "songsCard"
                    title: "SONGS · " + home.songs.length
                    link: "ALL SONGS"
                    onLinked: home.openPage("pipeline")
                    UiText { visible: home.songs.length === 0; Layout.fillWidth: true; wrapMode: Text.WordWrap
                             text: "No songs yet. Add one in STUDIO: it shows up here and moves toward a Short." }
                    Repeater {
                        model: home.songs.slice(0, home.listMax)
                        RowLayout {
                            id: songRow
                            required property var modelData
                            readonly property var nx: modelData.next || ({})
                            Layout.fillWidth: true
                            spacing: Ui.gapM
                            Rectangle {  // the cover, or the title's first letters
                                Layout.preferredWidth: Math.max(Ui.touch, Ui.dp(40)); Layout.preferredHeight: Layout.preferredWidth
                                radius: Ui.radiusS
                                color: Ui.c.background
                                clip: true
                                Image { anchors.fill: parent; source: songRow.modelData.cover || ""; fillMode: Image.PreserveAspectCrop
                                        asynchronous: true; sourceSize.width: 96; visible: status === Image.Ready }
                                UiText { anchors.centerIn: parent; visible: !songRow.modelData.cover; role: "label"; color: Ui.c.muted; elide: Text.ElideNone
                                         text: String(songRow.modelData.title || "").split(" ").filter(w => w.length).slice(0, 2).map(w => w[0].toUpperCase()).join("") }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { Layout.fillWidth: true; role: "body"; font.bold: true; color: Ui.c.bright_foreground
                                         text: songRow.modelData.title + (songRow.modelData.artist ? " · " + songRow.modelData.artist.replace(/\s*[-–]\s*Topic$/, "") : "") }
                                UiText { Layout.fillWidth: true; role: "caption"; color: songRow.modelData.done ? Ui.c.green : Ui.c.cyan
                                         text: songRow.modelData.stage_title || "" }
                            }
                            UiButton {
                                Layout.maximumWidth: Ui.dp(240)
                                size: "s"
                                text: songRow.nx.label || ""
                                visible: text !== ""
                                enabled: !!songRow.nx.enabled
                                tone: home.hueOf(songRow.nx.kind)
                                onClicked: home.go(songRow.nx)
                            }
                        }
                    }
                }

                Card {  // is practice paying off: the numbers, the charts a page away
                    objectName: "progressCard"
                    title: "PROGRESS"
                    link: "CHARTS"
                    onLinked: home.openPage("progress")
                    readonly property var tot: home.prog.totals || ({})
                    UiGrid {
                        Layout.fillWidth: true
                        minCell: 150; maxColumns: 3
                        Repeater {
                            model: [
                                { k: "STREAK", v: (home.prog.streak || 0) + (home.prog.streak === 1 ? " day" : " days") },
                                { k: "THIS WEEK", v: home.mins((home.prog.totals || {}).week_minutes) },
                                { k: "PASSES", v: String((home.prog.totals || {}).passes || 0) }
                            ]
                            ColumnLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 0
                                UiText { Layout.fillWidth: true; role: "label"; text: modelData.k }
                                UiText { Layout.fillWidth: true; role: "title"; font.bold: true; color: Ui.c.bright_foreground; text: modelData.v }
                            }
                        }
                    }
                }
            }
        }
    }
}
