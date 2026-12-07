import QtQuick

// Ivory push-button. Click = tune the preset, hold = store the current station on it.
Item {
    id: key
    property int number: 1
    property string stationName: ""
    property bool active: false
    property bool worn: false      // wasteland: yellowed, grubby ivory
    signal tune()
    signal store()
    width: 30; height: 46

    Rectangle {   // slot shadow
        anchors.fill: parent; anchors.topMargin: 3; radius: 5
        color: "#55000000"
    }
    Rectangle {
        id: face
        width: parent.width; height: parent.height - 4
        y: area.pressed ? 3 : 0
        radius: 5
        gradient: Gradient {
            GradientStop { position: 0; color: key.active ? (key.worn ? "#f0dca0" : "#fff4cf") : (key.worn ? "#e2cf9c" : "#f6ecd2") }
            GradientStop { position: 0.85; color: key.active ? (key.worn ? "#d9b86a" : "#f2d58c") : (key.worn ? "#b99d68" : "#d9caa4") }
            GradientStop { position: 1; color: key.worn ? "#7d6640" : "#a8946a" }
        }
        Rectangle {   // finger grime where it gets pressed, darker towards the bottom edge
            visible: key.worn
            anchors.fill: parent; radius: 5
            gradient: Gradient {
                GradientStop { position: 0; color: "#00000000" }
                GradientStop { position: 0.55; color: "#14402810" }
                GradientStop { position: 1; color: "#40301808" }
            }
        }
        border.color: "#6e5a36"; border.width: 1
        Behavior on y { NumberAnimation { duration: 60 } }
        Text {
            anchors.centerIn: parent; anchors.verticalCenterOffset: -4
            text: key.number
            color: "#4a3418"
            font { family: "Limelight"; pixelSize: 17 }
        }
        Rectangle {   // stored indicator
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 6 }
            width: 12; height: 3; radius: 1.5
            color: key.stationName ? (key.active ? "#ff8a1f" : "#c9762e") : "#b9a982"
        }
    }

    Timer { id: hold; interval: 650; onTriggered: { key.store(); flash.restart(); area.held = true } }
    SequentialAnimation {
        id: flash
        NumberAnimation { target: face; property: "opacity"; to: 0.4; duration: 90 }
        NumberAnimation { target: face; property: "opacity"; to: 1; duration: 200 }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        property bool held
        cursorShape: Qt.PointingHandCursor
        hoverEnabled: true
        onPressed: { held = false; hold.restart() }
        onReleased: { hold.stop(); if (!held) key.tune() }
        onCanceled: hold.stop()
    }
    Text {   // hover label (plain, no Controls dependency)
        visible: area.containsMouse
        anchors { bottom: parent.top; bottomMargin: 6; horizontalCenter: parent.horizontalCenter }
        text: key.stationName || "hold to store"
        color: "#ffe2a6"; font { family: "Archivo"; pixelSize: 12; weight: Font.Medium }
        style: Text.Outline; styleColor: "#2a1406"
    }
}
