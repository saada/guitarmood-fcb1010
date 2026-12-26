import QtQml

// Another object of the app, for HostTest: the fake bridge listens to it, reads it and asks it.
QtObject {
    property int level: 7
    property var answers: []
    signal spoke(var a, var b, var c)
    function answer(x, level) { answers = answers.concat([[x, level]]) }
}
