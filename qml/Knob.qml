import QtQuick
import QtQuick.Effects

// A radio knob. Drag up/down or scroll to turn; click to press.
// `value` 0..1 for bounded knobs (volume); `endless` knobs just emit `turned(steps)`.
// style "chrome": the set's own knurled chrome knob (pitted when `worn`).
// style "bakelite": a fluted black Bakelite knob with a cream index — a replacement scavenged from another set.
Item {
    id: knob
    property real value: 0.5
    property bool endless: false
    property string label: ""
    property string style: "chrome"
    property bool worn: false
    property color labelColor: "#1f2a24"
    property real angle: endless ? spin : -135 + 270 * value
    property real spin: 0
    signal turned(real steps)
    signal pressed()
    signal adjusted(real value)   // bounded knobs: the new value asked for (the owner sets `value`)
    width: 74; height: 92

    Rectangle {   // contact shadow
        x: 5; y: 8; width: 68; height: 68; radius: 34
        color: "#59000000"
    }

    // ---- chrome knob
    Item {
        id: chromeCap
        visible: knob.style === "chrome"
        width: 70; height: 70
        rotation: knob.angle
        Repeater {   // knurled skirt
            model: 40
            Rectangle {
                x: 35 - 1.2; y: 0; width: 2.4; height: 70; radius: 1.2
                rotation: index * 4.5
                gradient: Gradient {
                    GradientStop { position: 0; color: knob.worn ? "#8d918f" : "#e6e9ec" }
                    GradientStop { position: 0.07; color: knob.worn ? "#4a4d4b" : "#7d8287" }
                    GradientStop { position: 0.93; color: knob.worn ? "#4a4d4b" : "#7d8287" }
                    GradientStop { position: 1; color: knob.worn ? "#8d918f" : "#e6e9ec" }
                }
            }
        }
        Rectangle {
            anchors.centerIn: parent; width: 56; height: 56; radius: 28
            gradient: Gradient {
                GradientStop { position: 0; color: knob.worn ? "#cfd2cf" : "#fbfcfd" }
                GradientStop { position: 0.45; color: knob.worn ? "#8a8e8c" : "#b8bec4" }
                GradientStop { position: 0.55; color: knob.worn ? "#6e7270" : "#8d949b" }
                GradientStop { position: 1; color: knob.worn ? "#3c3f3d" : "#5c6369" }
            }
            border.color: "#2a2d2c"; border.width: 1
            Image { id: pits; anchors.fill: parent; source: radio.wear.patina; fillMode: Image.Tile; visible: false }
            Rectangle { id: pitMask; anchors.fill: parent; radius: width / 2; visible: false; layer.enabled: true }
            MultiEffect {   // pitting and tarnish
                anchors.fill: parent; visible: knob.worn; opacity: 0.55
                source: pits; maskEnabled: true; maskSource: pitMask
                saturation: -0.6
            }
            Rectangle {   // highlight
                x: 11; y: 6; width: 24; height: 13; radius: 7
                color: knob.worn ? "#30ffffff" : "#70ffffff"; rotation: -knob.angle - 25
            }
        }
        Rectangle { x: 35 - 2; y: 7; width: 4; height: 17; radius: 2; color: "#1d1f1e" }   // pointer
    }

    // ---- scavenged Bakelite knob (fluted, cream index)
    Item {
        id: bakeliteCap
        visible: knob.style === "bakelite"
        width: 70; height: 70
        rotation: knob.angle
        Repeater {   // flutes
            model: 14
            Rectangle {
                x: 35 - 6; y: 1; width: 12; height: 68; radius: 6
                rotation: index * (180 / 14)
                gradient: Gradient {
                    GradientStop { position: 0; color: "#4a3b30" }
                    GradientStop { position: 0.12; color: "#1c1612" }
                    GradientStop { position: 0.88; color: "#1c1612" }
                    GradientStop { position: 1; color: "#4a3b30" }
                }
            }
        }
        Rectangle {
            anchors.centerIn: parent; width: 52; height: 52; radius: 26
            gradient: Gradient {
                GradientStop { position: 0; color: knob.worn ? "#4a3d33" : "#5a4a3e" }
                GradientStop { position: 0.5; color: "#211a15" }
                GradientStop { position: 1; color: "#0e0b09" }
            }
            Rectangle {   // glossy highlight, scuffed when worn
                x: 10; y: 6; width: 22; height: 12; radius: 6
                color: knob.worn ? "#24ffffff" : "#45ffffff"; rotation: -knob.angle - 25
            }
        }
        Rectangle { x: 35 - 1.5; y: 6; width: 3; height: 20; radius: 1.5; color: knob.worn ? "#d9c99a" : "#f1e6c4" }
    }

    Text {   // stencil label sprayed on the enamel
        anchors.horizontalCenter: chromeCap.horizontalCenter; y: 76
        text: knob.label; color: knob.labelColor
        opacity: knob.worn ? 0.72 : 0.85
        font { family: "Stardos Stencil"; pixelSize: 12; weight: Font.Bold; letterSpacing: 2 }
    }

    MouseArea {
        width: 70; height: 70
        cursorShape: Qt.PointingHandCursor
        property real lastY
        property bool dragged
        onPressed: (m) => { lastY = m.y; dragged = false }
        onPositionChanged: (m) => {
            const dy = lastY - m.y
            if (Math.abs(dy) < 2 && !dragged) return
            dragged = true
            lastY = m.y
            knob.step(dy / 60)
        }
        onReleased: if (!dragged) knob.pressed()
        onWheel: (w) => knob.step(w.angleDelta.y / 120 * 0.06)
    }

    function step(d) {
        if (endless) { spin += d * 120; turned(d) }
        else adjusted(Math.max(0, Math.min(1, value + d)))
    }
}
