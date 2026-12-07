import QtQuick

// A slotted screw head; rusted with a stain bleeding into the wood when `worn`.
Item {
    id: screw
    property bool worn: false
    property real slot: 30
    width: 12; height: 12
    Rectangle {   // rust stain
        visible: screw.worn
        anchors.centerIn: parent; width: 30; height: 34; radius: 15
        gradient: Gradient {
            GradientStop { position: 0; color: "#00000000" }
            GradientStop { position: 0.45; color: "#55602a0c" }
            GradientStop { position: 1; color: "#00000000" }
        }
    }
    Rectangle {
        anchors.fill: parent; radius: 6
        gradient: Gradient {
            GradientStop { position: 0; color: screw.worn ? "#a8714a" : "#f0d68a" }
            GradientStop { position: 0.6; color: screw.worn ? "#6b3c1c" : "#a67a2e" }
            GradientStop { position: 1; color: screw.worn ? "#3a1e0c" : "#5a3c10" }
        }
        border.color: "#22140a"; border.width: 1
        Rectangle {
            anchors.centerIn: parent; width: 9; height: 2; radius: 1
            rotation: screw.slot; color: "#1a0e05"
        }
    }
}
