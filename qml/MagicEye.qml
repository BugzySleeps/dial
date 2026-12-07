import QtQuick

// The green "magic eye" tuning tube: the dark wedge closes when a station is locked in.
Item {
    id: eye
    property real lock: 0          // 0 = searching, 1 = tuned
    property bool on: true
    width: 40; height: 40
    Behavior on lock { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }

    Rectangle {
        anchors.fill: parent; radius: width / 2
        color: "#0c1a0c"; border.color: "#7a5a24"; border.width: 2
    }
    Canvas {
        id: c
        anchors.fill: parent; anchors.margins: 4
        property real lock: eye.lock
        property bool on: eye.on
        property real flicker: 0
        onLockChanged: requestPaint()
        onOnChanged: requestPaint()
        onFlickerChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d"), w = width, r = w / 2
            ctx.reset()
            if (!on) return
            const g = ctx.createRadialGradient(r, r, 2, r, r, r)
            g.addColorStop(0, "#d8ff9a"); g.addColorStop(0.5, "#5cff6a"); g.addColorStop(1, "#0d6a22")
            // shadow wedge: wide when searching, nearly closed when locked
            const half = (0.08 + 0.9 * (1 - lock)) * Math.PI / 2 + flicker * 0.06
            ctx.fillStyle = g
            ctx.beginPath()
            ctx.moveTo(r, r)
            ctx.arc(r, r, r, -Math.PI / 2 + half, -Math.PI / 2 - half + 2 * Math.PI)
            ctx.closePath()
            ctx.fill()
            ctx.fillStyle = "#0c1a0c"
            ctx.beginPath(); ctx.arc(r, r, r * 0.22, 0, 2 * Math.PI); ctx.fill()
        }
        NumberAnimation on flicker {
            running: eye.on && eye.lock < 0.9
            from: -1; to: 1; duration: 140; loops: Animation.Infinite
        }
    }
}
