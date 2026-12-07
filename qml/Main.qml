import QtQuick
import QtQuick.Window
import QtQuick.Effects
import QtCore

// Dial — a survivor's radio: a 1950s pressed-steel set in faded mint enamel that outlived the end of the world.
// Condition "wasteland" (chipped to rust, pitted chrome, cracked glass, scavenged repairs) or "mint" (factory fresh).
Window {
    id: win
    // full radio, or mini mode: just the radium dial window on a scrap of enamel
    readonly property int fullW: 460
    readonly property int fullH: 660
    width: fullW; height: fullH
    property alias mini: features.mini
    // resize in a safe order: loosen the limits, resize, then pin them (binding them to the size
    // made the window unable to grow back out of mini mode)
    function applySize() {
        const w = mini ? 400 : fullW, h = mini ? 136 : fullH
        minimumWidth = 0; minimumHeight = 0
        maximumWidth = 10000; maximumHeight = 10000
        width = w; height = h
        minimumWidth = w; maximumWidth = w
        minimumHeight = h; maximumHeight = h
    }
    onClosing: wm.quit()
    visible: true
    color: "transparent"
    flags: Qt.FramelessWindowHint
    title: "Dial"

    Settings { id: look; category: "look"; property bool wasteland: true }
    Settings { id: features; category: "features"; property bool smoothTuning: true; property bool mini: false }
    onMiniChanged: { if (mini) { stationLog.hide(); menu.visible = false } applySize() }

    // smooth tuning: while the globe turns slowly, let stations under the needle drift in
    Timer {
        interval: 300; repeat: true
        running: features.smoothTuning && radio.power && radio.ready && globe.userMoving && !win.mini
        property real lastLon: 0
        property real lastLat: 0
        onRunningChanged: if (running) { lastLon = globe.centreLon(); lastLat = globe.centreLat() }
        onTriggered: {
            const lo = globe.centreLon(), la = globe.centreLat()
            const moved = Math.abs(globe.wrap(lo - lastLon)) + Math.abs(la - lastLat)
            lastLon = lo; lastLat = la
            if (moved < 9) radio.drift(la, lo)   // slow enough to hear something: under ~30° a second
        }
    }
    readonly property bool worn: look.wasteland

    // radium paint on the dial glass
    readonly property color radium: "#b4ff98"
    readonly property color radiumMid: "#8fe67a"
    readonly property color radiumDim: "#5fa858"
    readonly property color stencilInk: "#1c2621"

    // a tired valve: in wasteland condition the dial light jitters a little and now and then dips
    property real flick: 1
    Timer {
        running: win.worn && radio.power; repeat: true; interval: 110
        onTriggered: win.flick = Math.random() < 0.04 ? 0.45 + Math.random() * 0.3 : 0.9 + Math.random() * 0.1
        onRunningChanged: if (!running) win.flick = 1
    }

    readonly property var st: radio.station
    readonly property string audioState: radio.audio.state     // off | tuning | buffering | playing | error
    readonly property bool tuned: radio.power && audioState === "playing"
    property bool searching: globe.moving

    // ------------------------------------------------------------------ tuning flow
    function tuneResult(pos, turns, ms) {
        if (pos && pos.length === 2) globe.goTo(pos[0], pos[1], turns || 0, ms || 700)
    }
    function surprise() { tuneResult(radio.surprise(), 2, 2600) }
    Connections {
        target: globe
        function onLanded(lat, lon) { win.tuneResult(radio.landAt(lat, lon)) }
        function onPicked(lat, lon) { win.tuneResult(radio.landAt(lat, lon), 0, 900) }
    }
    property bool started: false
    function startup() {   // once stations are available (may already be true when the window loads)
        if (started || !radio.ready) return
        started = true
        if (debugGenre) {
            const g = radio.genres.find(x => x.id === debugGenre)
            if (g) { stationLog.show(""); stationLog.tab = "genres"; stationLog.openGenre(g) }
        }
        if (debugTune) { const v = debugTune.split(","); win.tuneResult(radio.landAt(+v[0], +v[1]), 1, 1800) }
        else if (win.st.lat != null && !globe.moving) win.tuneResult([win.st.lat, win.st.lon], 0, 900)
    }
    Component.onCompleted: {
        applySize()
        if (debugView) {
            const v = debugView.split(","); globe.yaw = +v[0]; globe.pitch = +v[1]
            pickProbe.start()
        }
        else if (st.lat != null) { globe.yaw = globe.yawFor(st.lon); globe.pitch = Math.max(-60, Math.min(60, st.lat)) }
        startup()
    }
    Connections {
        target: radio
        function onReadyChanged() { win.startup() }
        function onRetuned(lat, lon) { if (!globe.moving) globe.goTo(lat, lon, 0, 900) }
        function onRaiseRequested() { win.raise(); win.requestActivate() }
    }

    // what you'd write on a bit of tape for a preset, never cut mid-word:
    // a call sign if the name has one (KEXP, NTS), else the first real word if it fits (FIP, JAZZ24),
    // else initials ("Radio Paradise Main Mix" -> "RP")
    function tapeName(name) {
        if (!name) return ""
        const words = name.replace(/[^\p{L}\p{N} ]+/gu, " ").split(/\s+/).filter(w => w)
        const notCalls = /^(FM|AM|HD|DAB|EU|UK|US|USA|AAC|MP3|OGG|HQ|LQ|TV|DJ|LIVE|HITS|RADIO|THE)$/
        const call = words.slice(0, 3).find(w => /^[A-Z][A-Z0-9]{1,5}$/.test(w) && !notCalls.test(w))
        if (call) return call
        const skip = /^(radio|rádio|the|fm|am|la|le|el|die|das|de|du)$/i
        const real = words.filter(w => !skip.test(w))
        if (real.length && real[0].length <= 6) return real[0].toUpperCase()
        return words.slice(0, 2).map(w => w[0]).join("").toUpperCase()
    }

    // ------------------------------------------------------------------ keyboard
    Item {
        id: keys
        focus: true
        Keys.onPressed: (e) => {
            // Shift+1..6 arrive as the shifted symbols on a real keyboard (!, @, #, $, %, ^)
            const shifted = [Qt.Key_Exclam, Qt.Key_At, Qt.Key_NumberSign, Qt.Key_Dollar, Qt.Key_Percent, Qt.Key_AsciiCircum]
            const sn = shifted.indexOf(e.key)
            const n = sn >= 0 ? sn : e.key - Qt.Key_1
            const store = sn >= 0 || (e.modifiers & Qt.ShiftModifier)
            if (e.key === Qt.Key_Escape && menu.visible) menu.visible = false
            else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Slash || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                if (win.mini) win.mini = false   // the log lives on the full radio
                stationLog.show("")
            }
            else if (e.key === Qt.Key_Space) surprise()
            else if (e.key === Qt.Key_N) win.tuneResult(radio.nextNearby())
            else if (e.key === Qt.Key_F) radio.toggleStar("")
            else if (e.key === Qt.Key_S) win.tuneResult(radio.sunTune(e.modifiers & Qt.ShiftModifier ? "night" : "sunrise"))
            else if (e.key === Qt.Key_Left || e.key === Qt.Key_Right) { globe.vYaw += (e.key === Qt.Key_Left ? 1 : -1) * 120; globe.armed = true }
            else if (e.key === Qt.Key_Up) radio.audio.volume += 5
            else if (e.key === Qt.Key_Down) radio.audio.volume -= 5
            else if (e.key === Qt.Key_P) radio.togglePower()
            else if (e.key === Qt.Key_M) win.mini = !win.mini
            else if (n >= 0 && n < 6) {
                if (store) radio.presetSave(n)
                else win.tuneResult(radio.presetTune(n), 0, 1200)
            }
            else if (e.key === Qt.Key_Q && (e.modifiers & Qt.ControlModifier)) wm.quit()
            else return
            e.accepted = true
        }
    }

    // ------------------------------------------------------------------ cabinet
    Item {
        id: cabinet
        // in mini mode the cabinet slides so only the dial window (body 32,388) shows, 12px in from the edge
        x: win.mini ? -20 : 10; y: win.mini ? -376 : 6; width: 440; height: 628
        layer.enabled: win.mini
        layer.effect: MultiEffect {
            maskEnabled: true; maskSource: miniMask
            maskThresholdMin: 0.5; maskSpreadAtMin: 1.0
        }

        // shadow on the desk
        Rectangle {
            anchors.fill: body; anchors.topMargin: 12; anchors.leftMargin: 5; anchors.rightMargin: -5; anchors.bottomMargin: -10
            topLeftRadius: 120; topRightRadius: 120; bottomLeftRadius: 22; bottomRightRadius: 22
            color: "#5c000000"
        }
        // rubber feet
        Repeater {
            model: [64, 336]
            Rectangle { x: modelData; y: cabinet.height - 14; width: 40; height: 14; radius: 5; color: "#151514" }
        }

        Item {
            id: body
            width: parent.width; height: parent.height - 10

            Image {   // pressed steel in mint enamel (chipped to rust in wasteland condition)
                anchors.fill: parent
                source: win.worn ? radio.body.cabinetWorn : radio.body.cabinetMint
                opacity: radio.power ? 1 : 0.94
            }
            // light from above on a rounded steel shell: bright crown, darker skirt
            Rectangle {
                anchors.fill: parent
                topLeftRadius: 120; topRightRadius: 120; bottomLeftRadius: 22; bottomRightRadius: 22
                gradient: Gradient {
                    GradientStop { position: 0; color: win.worn ? "#30fffbe8" : "#4cffffff" }
                    GradientStop { position: 0.22; color: "#00ffffff" }
                    GradientStop { position: 0.82; color: "#00000000" }
                    GradientStop { position: 1; color: "#4d0a120e" }
                }
                border.color: "#202723"; border.width: 2
            }
            Rectangle {   // pressed-in seam that follows the body
                anchors.fill: parent; anchors.margins: 9
                topLeftRadius: 112; topRightRadius: 112; bottomLeftRadius: 15; bottomRightRadius: 15
                color: "transparent"; border.color: "#3a10261c"; border.width: 2
                Rectangle {
                    anchors.fill: parent; anchors.margins: 2
                    topLeftRadius: 110; topRightRadius: 110; bottomLeftRadius: 13; bottomRightRadius: 13
                    color: "transparent"; border.color: "#38ffffff"; border.width: 1
                }
            }

            // scavenged repair: a galvanised plate riveted over a hole
            Image {
                visible: win.worn
                x: 6; y: 332; width: 74; height: 45
                source: radio.body.patch
                rotation: -7
            }

            // screws holding the shell together
            Repeater {
                model: [[50, 92, 20], [378, 92, 115], [10, 446, 70], [418, 446, 160]]
                Screw { x: modelData[0]; y: modelData[1]; slot: modelData[2]; worn: win.worn }
            }

            // No drag-to-move on the body: the radio stays put unless you Super+drag it like any window.
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: menu.visible = !menu.visible
            }
        }

        // ---------------------------------------------------------- chrome script nameplate
        Item {
            id: plate
            anchors.horizontalCenter: parent.horizontalCenter; y: 12
            width: 180; height: 58
            Text {   // the shadow the badge casts on the enamel
                anchors.horizontalCenter: parent.horizontalCenter; anchors.horizontalCenterOffset: 2; y: 3
                text: "Dial"
                font { family: "Yellowtail"; pixelSize: 50 }
                color: "#801a241f"
                style: Text.Outline; styleColor: "#801a241f"
            }
            Rectangle {
                id: chromeFill
                anchors.fill: script
                visible: false
                gradient: Gradient {   // chrome: sky above the horizon line, ground below
                    GradientStop { position: 0; color: "#ffffff" }
                    GradientStop { position: 0.44; color: win.worn ? "#c6cac7" : "#dfe5ea" }
                    GradientStop { position: 0.5; color: win.worn ? "#4a4e4c" : "#565d63" }
                    GradientStop { position: 0.6; color: win.worn ? "#8a8e8b" : "#a7aeb4" }
                    GradientStop { position: 1; color: win.worn ? "#e4e6e3" : "#ffffff" }
                }
            }
            Text {
                id: script
                anchors.horizontalCenter: parent.horizontalCenter; y: 0
                text: "Dial"
                font { family: "Yellowtail"; pixelSize: 50 }
                color: "white"
                visible: false
                layer.enabled: true
            }
            MultiEffect {
                anchors.fill: script
                source: chromeFill
                maskEnabled: true
                maskSource: script
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter; y: 66
            text: "WORLD RECEIVER"
            font { family: "Stardos Stencil"; pixelSize: 10; weight: Font.Bold; letterSpacing: 3 }
            color: win.stencilInk; opacity: win.worn ? 0.6 : 0.75
        }

        // ---------------------------------------------------------- porthole with the globe
        Item {
            id: porthole
            width: 304; height: 304
            anchors.horizontalCenter: parent.horizontalCenter; y: 78

            Item {   // speaker grille behind the globe
                anchors.fill: parent; anchors.margins: 12
                Image { id: cloth; anchors.fill: parent; source: radio.clothTexture; fillMode: Image.Tile; visible: false }
                Rectangle { id: clothMask; anchors.fill: parent; radius: width / 2; visible: false; layer.enabled: true }
                MultiEffect {
                    anchors.fill: parent; source: cloth; maskEnabled: true; maskSource: clothMask
                    saturation: -0.5; brightness: -0.12
                }
                Rectangle {   // inner shadow under the bezel
                    anchors.fill: parent; radius: width / 2
                    gradient: Gradient {
                        GradientStop { position: 0; color: "#a6000000" }
                        GradientStop { position: 0.2; color: "#00000000" }
                        GradientStop { position: 1; color: "#4d000000" }
                    }
                }
            }
            Globe {
                id: globe
                visible: !win.mini   // no 3D work while tucked away
                anchors.fill: parent; anchors.margins: 16
                texture: radio.globeTexture
                sun: radio.sun
                marker: win.st.lat != null ? { lat: win.st.lat, lon: win.st.lon } : null
            }
            // tuning needle + reticle, radium-tipped
            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter; y: 2
                width: 3; height: parent.height / 2 - 18; radius: 1.5
                gradient: Gradient {
                    GradientStop { position: 0; color: "#202421" }
                    GradientStop { position: 0.75; color: "#5a6a5c" }
                    GradientStop { position: 1; color: win.radium }
                }
            }
            Rectangle {
                anchors.centerIn: parent; width: 22; height: 22; radius: 11
                color: "transparent"; border.color: win.tuned ? win.radium : "#e6efe6"; border.width: 2
                opacity: 0.9
            }
            // glass
            Rectangle {
                anchors.fill: parent; anchors.margins: 12; radius: width / 2
                gradient: Gradient {
                    GradientStop { position: 0; color: win.worn ? "#1cffffff" : "#33ffffff" }
                    GradientStop { position: 0.35; color: "#00ffffff" }
                }
            }
            Image {   // cracked, smudged, dusty glass
                anchors.fill: parent; anchors.margins: 12
                source: radio.wear.glass
                visible: win.worn
                opacity: 0.7
            }
            Image {   // chrome bezel ring
                anchors.fill: parent
                source: win.worn ? radio.body.chromeWorn : radio.body.chromeMint
            }
        }

        // ---------------------------------------------------------- dial window: radium paint on dark glass
        Rectangle {
            id: dial
            x: 32; y: 388; width: 376; height: 112; radius: 10
            color: "#0a0f0b"
            border.color: win.worn ? "#7f8583" : "#c4cacf"; border.width: 3   // chrome surround
            MouseArea {   // click the dial window to open the station log
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: stationLog.show("")
            }
            Rectangle {   // valve glow behind the glass
                anchors.fill: parent; anchors.margins: 3; radius: 8
                opacity: (radio.power ? (win.tuned ? 0.5 : 0.3) : 0) * win.flick
                Behavior on opacity { enabled: !win.worn; NumberAnimation { duration: 500 } }
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#002a4a20" }
                    GradientStop { position: 0.5; color: "#5532622a" }
                    GradientStop { position: 1; color: "#002a4a20" }
                }
            }

            // the scale: AM-style numbers in radium paint, civil-defence triangles, and a pointer that follows
            // the globe's longitude, west to east: the world is the dial
            Item {
                id: dialScale
                x: 14; y: 7; width: parent.width - 28; height: 16
                opacity: (radio.power ? 0.9 : 0.25) * (0.8 + 0.2 * win.flick)
                Repeater {
                    model: 37
                    Rectangle {
                        x: index * dialScale.width / 36 - 0.5; y: index % 3 === 0 ? 8 : 11
                        width: 1; height: index % 3 === 0 ? 7 : 4
                        color: win.radiumDim
                    }
                }
                Repeater {
                    model: [[0, "55"], [6, "60"], [12, "70"], [18, "80"], [24, "100"], [30, "120"], [36, "160"]]
                    Text {
                        x: modelData[0] * dialScale.width / 36 - width / 2; y: -2
                        text: modelData[1]
                        color: win.radiumDim
                        font { family: "Archivo"; pixelSize: 8; weight: Font.Bold }
                    }
                }
                Repeater {   // CONELRAD civil-defence marks (640 and 1240 kc on real sets)
                    model: [8.5, 28.5]
                    Text {
                        x: modelData * dialScale.width / 36 - width / 2; y: 4
                        text: "▲"; color: win.radiumMid
                        font.pixelSize: 7
                    }
                }
                Rectangle {   // pointer: where the globe is facing
                    x: ((globe.wrap(-globe.yaw) + 180) / 360) * dialScale.width - 1
                    y: 2; width: 2; height: 15; radius: 1
                    color: "#ff7a3a"
                }
            }

            Item {
                id: dialText
                x: 14; y: 28; width: parent.width - 28 - 52; height: parent.height - 40
                opacity: (radio.power ? 1 : 0.16) * (0.75 + 0.25 * win.flick)
                Behavior on opacity { enabled: !win.worn; NumberAnimation { duration: 400 } }
                layer.enabled: true
                layer.effect: MultiEffect {
                    shadowEnabled: radio.power
                    shadowColor: "#3dff2a"; shadowBlur: 0.55; shadowOpacity: 0.75
                    shadowHorizontalOffset: 0; shadowVerticalOffset: 0
                }
                Column {
                    width: parent.width
                    spacing: 2
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: !radio.ready ? radio.status
                              : win.searching ? win.coordText()
                              : win.st.name || (radio.band ? `Spin for ${radio.bandName}` : "Spin the globe to tune")
                        color: win.radium
                        font { family: "Archivo"; pixelSize: 20; weight: Font.Bold }
                    }
                    Row {   // place (gives way first), then the local time and the weather there
                        width: parent.width
                        visible: !!win.st.name && !win.searching
                        spacing: 10
                        Text {
                            width: Math.min(implicitWidth, parent.width - whenText.implicitWidth - parent.spacing)
                            elide: Text.ElideRight
                            text: [win.st.city, win.st.country].filter(x => x).join(", ")
                            color: win.radiumMid
                            font { family: "Archivo"; pixelSize: 14; weight: Font.Medium }
                        }
                        Text {
                            id: whenText
                            text: [win.st.time ? win.st.time + (radio.weather ? "" : " local") : "", radio.weather]
                                  .filter(x => x).join("   ")
                            color: win.radiumMid
                            font { family: "Archivo"; pixelSize: 14; weight: Font.Medium }
                        }
                    }
                    Item {   // now playing, scrolls when long
                        width: parent.width; height: 18; clip: true
                        visible: !win.searching
                        Text {
                            id: np
                            text: !radio.power ? ""
                                  : win.audioState === "tuning" || win.audioState === "buffering" ? "Tuning…"
                                  : win.audioState === "error" ? "Off the air — turning the dial…"
                                  : radio.audio.title ? radio.audio.title
                                  : (win.st.tags || (radio.ready ? `${radio.stationCount.toLocaleString()} stations on the globe` : ""))
                            color: win.radiumMid
                            font { family: "Archivo"; pixelSize: 13; weight: Font.Medium; italic: !radio.audio.title }
                            property bool scrolls: width > parent.width
                            onTextChanged: x = 0
                            NumberAnimation on x {
                                running: np.scrolls && radio.power
                                from: 0; to: -(np.width - np.parent.width + 30)
                                duration: Math.max(4000, (np.width - np.parent.width) * 40)
                                loops: Animation.Infinite; easing.type: Easing.InOutSine
                            }
                        }
                    }
                }
            }
            MagicEye {
                anchors { right: parent.right; rightMargin: 12; top: parent.top; topMargin: 32 }
                on: radio.power
                lock: win.tuned ? 1 : 0
            }
            Text {   // band: the genre the globe is lit up for
                anchors { left: parent.left; leftMargin: 14; bottom: parent.bottom; bottomMargin: 7 }
                visible: radio.band !== ""
                text: `${radio.bandName.toUpperCase()} BAND`
                color: win.radiumMid
                opacity: (radio.power ? 1 : 0.16) * (0.75 + 0.25 * win.flick)
                font { family: "Archivo"; pixelSize: 10; weight: Font.Bold; letterSpacing: 1.5 }
            }
            Star {   // the playing station is starred: a radium-painted star on the glass
                anchors { right: codecText.left; rightMargin: 8; verticalCenter: codecText.verticalCenter }
                width: 10; height: 10
                visible: !!win.st.starred
                color: win.radiumMid
                opacity: (radio.power ? 1 : 0.16) * (0.75 + 0.25 * win.flick)
            }
            Text {
                id: codecText
                anchors { right: parent.right; rightMargin: 12; bottom: parent.bottom; bottomMargin: 7 }
                visible: radio.power && !!win.st.codec
                text: `${win.st.codec || ""}${win.st.bitrate ? " " + win.st.bitrate : ""}`
                color: win.radiumDim; font { family: "Archivo"; pixelSize: 10; weight: Font.Bold; letterSpacing: 1 }
            }
            Rectangle {   // glass reflection
                anchors.fill: parent; anchors.margins: 3; radius: 8
                gradient: Gradient {
                    GradientStop { position: 0; color: "#1affffff" }
                    GradientStop { position: 0.4; color: "#00ffffff" }
                }
            }
            Image {   // dust + a scratch on the dial glass
                anchors.fill: parent; anchors.margins: 3
                source: radio.wear.dial
                visible: win.worn
            }
        }

        // ---------------------------------------------------------- station log (slides over the globe)
        StationLog {
            id: stationLog
            worn: win.worn
            x: 30; y: 84; width: 380; height: 300
            onTuned: (pos) => { if (pos && pos.length === 2) globe.goTo(pos[0], pos[1], 1, 1600) }
            onOpenChanged: if (!open) keys.forceActiveFocus()
        }

        // ---------------------------------------------------------- controls
        Knob {
            id: volume
            x: 30; y: 510
            style: "chrome"; worn: win.worn; labelColor: win.stencilInk
            label: radio.power ? "VOLUME" : "OFF"
            value: radio.audio.volume / 100
            onAdjusted: (v) => radio.audio.volume = Math.round(v * 100)
            onPressed: radio.togglePower()
        }

        // preset labels: masking tape and marker pen (wasteland) or typed card strips (mint)
        Row {
            id: tapeRow
            visible: !win.mini
            anchors.horizontalCenter: parent.horizontalCenter; y: 503
            spacing: -3
            Repeater {
                model: 6
                Item {
                    readonly property string label: win.tapeName(radio.presets[index] ? radio.presets[index].name : "")
                    width: 41; height: 22
                    rotation: win.worn ? [-4, 3, -2, 5, -3, 2][index] : 0
                    Image {
                        anchors.fill: parent
                        visible: win.worn
                        source: radio.body.tape[index]
                    }
                    Rectangle {
                        anchors.fill: parent; anchors.margins: 1
                        visible: !win.worn
                        radius: 2; color: "#f3ead2"; border.color: "#b9ae8e"
                    }
                    Text {
                        anchors.centerIn: parent
                        width: parent.width - 4
                        horizontalAlignment: Text.AlignHCenter
                        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 10
                        text: parent.label
                        color: win.worn ? "#16130f" : "#2b2118"
                        font { family: win.worn ? "Permanent Marker" : "Special Elite"; pixelSize: 12 }
                    }
                }
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 528
            spacing: 8
            Repeater {
                model: 6
                PresetKey {
                    number: index + 1
                    stationName: radio.presets[index] ? (radio.presets[index].name || "") : ""
                    active: !!radio.presets[index] && radio.presets[index].uuid === win.st.uuid
                    onTune: win.tuneResult(radio.presetTune(index), 0, 1200)
                    onStore: radio.presetSave(index)
                    worn: win.worn
                }
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter; y: 585
            text: "PRESETS"
            color: win.stencilInk; opacity: win.worn ? 0.72 : 0.85
            font { family: "Stardos Stencil"; pixelSize: 12; weight: Font.Bold; letterSpacing: 2 }
        }
        Knob {
            id: tune
            x: 336; y: 510
            endless: true
            style: win.worn ? "bakelite" : "chrome"; worn: win.worn; labelColor: win.stencilInk
            label: "TUNING"
            onTurned: (steps) => { globe.vYaw = 0; globe.yaw = globe.wrap(globe.yaw - steps * 25); globe.armed = true; settle.restart() }
            onPressed: win.surprise()
        }
        Timer { id: settle; interval: 450; onTriggered: if (globe.armed && !globe.moving) { globe.armed = false; globe.landed(globe.centreLat(), globe.centreLon()) } }
    }

    Timer { id: pickProbe; interval: 1500; onTriggered: globe.debugPick(globe.width / 2, globe.height / 2) }

    function coordText() {
        const la = globe.centreLat(), lo = globe.centreLon()
        return `${Math.abs(la).toFixed(1)}°${la >= 0 ? "N" : "S"}   ${Math.abs(lo).toFixed(1)}°${lo >= 0 ? "E" : "W"}`
    }

    // ------------------------------------------------------------------ right-click menu
    MouseArea {   // a click anywhere else closes the menu
        anchors.fill: parent
        visible: menu.visible
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPressed: menu.visible = false
    }
    Rectangle {
        id: menu
        visible: false
        x: 100; y: 190; width: 260; height: col.height + 16; radius: 8
        color: "#efe6cf"; border.color: "#5a5446"; border.width: 1
        Column {
            id: col
            x: 8; y: 8; width: parent.width - 16
            Repeater {
                model: [
                    ["Station log…   (Tab)", () => stationLog.show("")],
                    ["Surprise me   (Space)", () => win.surprise()],
                    ["Another station nearby   (N)", () => win.tuneResult(radio.nextNearby())],
                    [win.st.starred ? "Unstar this station   (F)" : "Star this station   (F)", () => radio.toggleStar("")],
                    ["Somewhere at sunrise   (S)", () => win.tuneResult(radio.sunTune("sunrise"))],
                    ["Somewhere in the dead of night   (Shift+S)", () => win.tuneResult(radio.sunTune("night"))],
                    [(features.smoothTuning ? "[x]" : "[ ]") + " Smooth tuning", () => features.smoothTuning = !features.smoothTuning],
                    [(radio.songAlerts ? "[x]" : "[ ]") + " Song alerts", () => radio.songAlerts = !radio.songAlerts],
                    ["Mini mode   (M)", () => win.mini = true],
                    ...(wm.hasTray ? [["Hide to tray", () => wm.toggleShown()]] : []),
                    [radio.power ? "Turn off   (P)" : "Turn on   (P)", () => radio.togglePower()],
                    [win.worn ? "Condition: switch to Mint" : "Condition: switch to Wasteland", () => look.wasteland = !look.wasteland],
                    ["Quit   (Ctrl+Q)", () => wm.quit()],
                ]
                Rectangle {
                    width: col.width; height: 30; radius: 5
                    color: ma.containsMouse ? "#d8cfb4" : "transparent"
                    Text { x: 10; anchors.verticalCenter: parent.verticalCenter; text: modelData[0]; color: "#2a2620"
                        font { family: "Archivo"; pixelSize: 14; weight: Font.Medium } }
                    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; onClicked: { menu.visible = false; modelData[1]() } }
                }
            }
        }
    }

    // ------------------------------------------------------------------ mini mode
    Item {   // the shape the cabinet is cut to in mini mode (cabinet coordinates)
        id: miniMask
        width: 440; height: 628
        visible: false
        layer.enabled: true
        Rectangle { x: 20; y: 376; width: 400; height: 136; radius: 20 }
    }
    Rectangle {   // the cut edge of the enamel scrap
        visible: win.mini
        anchors.fill: parent
        radius: 20; color: "transparent"
        border { color: "#2a2018"; width: 1.5 }
        opacity: 0.6
    }
    MouseArea {   // mini: double-click (or right-click) for the whole radio, scroll for volume
        visible: win.mini
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onDoubleClicked: win.mini = false
        onClicked: (m) => { if (m.button === Qt.RightButton) win.mini = false }
        onWheel: (w) => radio.audio.volume += w.angleDelta.y > 0 ? 4 : -4
    }
}
