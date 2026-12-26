import QtQml

QtObject { property Timer t: Timer { interval: 400; running: true; onTriggered: Qt.exit(0) } }
