import QtQuick

// The station log: a paper card that slides down over the globe.
//   Hand-picked — a curated list.   Genres — music genres and station types (Christian, News, Sports…);
//   open one to list its stations and "light up the globe" for it.   Typing searches call signs, frequencies, genres.
// Enter / click tunes; Esc closes.
Item {
    id: log
    property bool open: false
    property string tab: "picked"          // picked | starred | genres | songs | stamps
    property var genre: null               // the genre being looked at, {id, name, count}
    property bool worn: false              // wasteland condition: the sheet is foxed, ring-stained, dog-eared
    signal tuned(var pos)
    clip: true

    function show(initial) {
        input.text = initial || ""
        list.currentIndex = 0
        open = true
        input.forceActiveFocus()
    }
    function hide() { open = false; input.focus = false }
    function tuneAt(i) {
        const m = list.model
        if (!list.visible || !m || i < 0 || i >= m.length) return
        const pos = radio.tune(m[i].uuid)
        hide()
        log.tuned(pos)
    }
    function openGenre(g) {
        genre = g
        list.currentIndex = 0
        radio.openGenre(g.id)
    }

    readonly property bool searching: input.text.trim().length > 0
    readonly property bool showGrid: !searching && tab === "genres" && !genre
    readonly property color ink: "#2b2118"
    readonly property color faded: "#5a4a34"     // ≥4.5:1 on the sheet
    readonly property color amber: "#e9b44c"

    component Tab: Text {
        property bool on: false
        signal clicked()
        color: on ? log.ink : log.faded
        font { family: "Archivo"; pixelSize: 13; weight: on ? Font.Bold : Font.Medium }
        Rectangle {   // a red pencil stroke under the chosen tab
            visible: parent.on; anchors.top: parent.bottom; anchors.topMargin: 1; x: -2
            width: parent.width + 4; height: 2.2; radius: 1.1; rotation: -1.2
            color: "#b8322a"; opacity: 0.8
        }
        MouseArea { anchors.fill: parent; anchors.margins: -5; cursorShape: Qt.PointingHandCursor; onClicked: parent.clicked() }
    }

    Rectangle {
        id: card
        width: parent.width; height: parent.height
        y: log.open ? 0 : -height - 10
        Behavior on y { NumberAnimation { duration: 320; easing.type: log.open ? Easing.OutBack : Easing.InCubic; easing.overshoot: 0.6 } }
        radius: 10
        border.color: "#8a6a2c"; border.width: 2
        gradient: Gradient {
            GradientStop { position: 0; color: "#f4ead0" }
            GradientStop { position: 1; color: "#e6d6ac" }
        }

        Image {   // wasteland: foxing, a coffee ring, a yellowed rim, a dog-eared corner
            anchors.fill: parent; anchors.margins: 1
            visible: log.worn
            source: radio.wear.log
        }

        // ruled lines + red margin, like a real log book
        Repeater {
            model: Math.max(0, Math.floor((card.height - 100) / 44) + 1)
            Rectangle { x: 12; width: card.width - 24; y: 100 + index * 44 + 43; height: 1; color: "#3d6fa8"; opacity: log.showGrid ? 0.06 : 0.14 }
        }
        Rectangle { x: 38; y: 0; width: 1.5; height: card.height; color: "#c0392b"; opacity: 0.35 }

        Text {   // the sheet's printed form title
            x: 50; y: 6
            text: "Station Log"
            color: log.ink
            font { family: "Archivo"; pixelSize: 15; weight: Font.Bold }
        }
        Text {   // close
            anchors { right: parent.right; rightMargin: 14; top: parent.top; topMargin: 8 }
            text: "close"; color: log.faded
            font { family: "Special Elite"; pixelSize: 13 }
            MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: log.hide() }
        }

        // ---- "Tune to: ____"
        Row {
            x: 50; y: 30; spacing: 8
            Text {
                height: 30; verticalAlignment: Text.AlignVCenter
                text: "Tune to:"
                color: log.ink
                font { family: "Special Elite"; pixelSize: 19 }
            }
            Item {
                width: card.width - 170; height: 30
                TextInput {
                    id: input
                    width: parent.width; height: parent.height
                    verticalAlignment: TextInput.AlignVCenter
                    color: log.ink
                    font { family: "Special Elite"; pixelSize: 21 }
                    selectionColor: "#e0b05a"
                    clip: true
                    onTextChanged: { list.currentIndex = 0; debounce.restart() }
                    Keys.onPressed: (e) => {
                        if (e.key === Qt.Key_Escape) {
                            if (log.genre && !log.searching) log.genre = null; else log.hide()
                            e.accepted = true
                        }
                        else if (e.key === Qt.Key_Down) { if (list.visible) list.incrementCurrentIndex(); e.accepted = true }
                        else if (e.key === Qt.Key_Up) { if (list.visible) list.decrementCurrentIndex(); e.accepted = true }
                        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { log.tuneAt(list.currentIndex); e.accepted = true }
                    }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width; elide: Text.ElideRight
                    visible: !input.text
                    text: "call sign, 94.5 or genre"
                    color: log.faded
                    font { family: "Special Elite"; pixelSize: 15 }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1.5; color: log.ink; opacity: 0.55 }
            }
        }
        Timer { id: debounce; interval: 280; onTriggered: radio.search(input.text) }

        // ---- tabs / section line
        Row {
            x: 50; y: 72; spacing: 14
            visible: !log.searching && !log.genre
            Tab { text: "Hand-picked"; on: log.tab === "picked"; onClicked: { log.tab = "picked"; list.currentIndex = 0 } }
            Tab { text: "Starred"; on: log.tab === "starred"; onClicked: { log.tab = "starred"; list.currentIndex = 0 } }
            Tab { text: "Genres"; on: log.tab === "genres"; onClicked: log.tab = "genres" }
            Tab { text: "Songs"; on: log.tab === "songs"; onClicked: log.tab = "songs" }
            Tab { text: "Stamps"; on: log.tab === "stamps"; onClicked: log.tab = "stamps" }
        }
        Row {   // inside a genre: back + its name
            x: 50; y: 72; spacing: 10
            visible: !log.searching && !!log.genre
            Tab { text: "Genres"; onClicked: log.genre = null }
            Text { text: "/"; color: log.faded; font { family: "Archivo"; pixelSize: 13; weight: Font.Medium } }
            Text {
                text: log.genre ? `${log.genre.name}${radio.searching ? "  ·  tuning in more…" : ""}` : ""
                color: log.ink
                font { family: "Archivo"; pixelSize: 13; weight: Font.Bold }
            }
        }
        Text {
            x: 50; y: 72
            visible: log.searching
            text: radio.searching && list.count === 0 ? "Searching the airwaves…"
                  : list.count === 0 ? `Nothing on the air for “${input.text.trim()}”`
                  : `${list.count} station${list.count === 1 ? "" : "s"} for “${input.text.trim()}”${radio.searching ? "  ·  still searching…" : ""}`
            color: log.faded
            font { family: "Archivo"; pixelSize: 12; weight: Font.Medium }
        }
        // light the globe up for this genre: a typed checkbox line on the form (or, from the grid, the band that's on)
        Text {
            id: lightBtn
            readonly property bool lit: !!log.genre && radio.band === log.genre.id
            visible: !log.searching && !!log.genre
            anchors { right: parent.right; rightMargin: 14; top: parent.top; topMargin: 71 }
            text: lightBtn.lit ? "[x] Light up the globe" : "[ ] Light up the globe"
            color: lightBtn.lit ? "#8a2a1c" : log.ink
            font { family: "Special Elite"; pixelSize: 14 }
            MouseArea {
                anchors.fill: parent; anchors.margins: -5; cursorShape: Qt.PointingHandCursor
                onClicked: radio.setBand(lightBtn.lit ? "" : log.genre.id)
            }
        }

        // ---- genres grid
        Flickable {
            id: grid
            visible: log.showGrid
            x: 46; y: 100; width: card.width - 58; height: card.height - 106
            clip: true
            contentHeight: gridCol.height + 8
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: gridCol
                width: grid.width
                spacing: 6
                Text {   // the band that's lit, typed at the top of the page
                    visible: radio.band !== ""
                    text: `[x] ${radio.bandName} lit on the globe   (clear)`
                    color: "#8a2a1c"
                    font { family: "Special Elite"; pixelSize: 14 }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: radio.setBand("") }
                }
                Repeater {
                    model: ["Music", "Talk & more", "Languages"]
                    Column {
                        required property string modelData
                        width: gridCol.width
                        spacing: 5
                        Text {
                            text: modelData
                            color: log.ink
                            font { family: "Archivo"; pixelSize: 13; weight: Font.Bold }
                        }
                        Flow {
                            width: parent.width
                            spacing: 6
                            Repeater {
                                model: radio.genres.filter(g => g.group === modelData)
                                Rectangle {
                                    required property var modelData
                                    readonly property bool lit: radio.band === modelData.id
                                    width: chip.width + 18; height: 26; radius: 4
                                    color: lit ? log.amber : chipArea.containsMouse ? "#efe1b8" : "#f7efd9"
                                    border.color: lit ? "#8a5a12" : "#a8916a"; border.width: 1
                                    Row {
                                        id: chip
                                        anchors.centerIn: parent
                                        spacing: 5
                                        Text {
                                            text: modelData.name
                                            color: log.ink
                                            font { family: "Special Elite"; pixelSize: 13 }
                                        }
                                        Text {
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: modelData.count
                                            color: log.faded
                                            font { family: "Archivo"; pixelSize: 11; weight: Font.Medium }
                                        }
                                    }
                                    MouseArea {
                                        id: chipArea
                                        anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: log.openGenre(modelData)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        Text {   // nothing starred yet
            x: 50; y: 110; width: card.width - 70
            visible: !log.searching && !log.genre && log.tab === "starred" && radio.starred.length === 0
            wrapMode: Text.WordWrap
            text: "Nothing starred yet. Press F while a station is playing, or click the margin beside any station in this log."
            color: "#3a3630"
            font { family: "Special Elite"; pixelSize: 14 }
        }

        // ---- songs heard: titles the stations sent, written down as they played
        readonly property bool showSongs: !log.searching && !log.genre && log.tab === "songs"
        Text {
            x: 50; y: 110; width: card.width - 70
            visible: card.showSongs && radio.songs.length === 0
            wrapMode: Text.WordWrap
            text: "No songs written down yet. Whenever a station sends the title of what it's playing, it gets noted here."
            color: "#3a3630"
            font { family: "Special Elite"; pixelSize: 14 }
        }
        ListView {
            id: songList
            visible: card.showSongs
            x: 12; y: 100; width: card.width - 24; height: card.height - 104
            clip: true
            model: radio.songs
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                id: song
                required property var modelData
                width: songList.width; height: 44
                Rectangle { anchors.fill: parent; color: "#f3dfa4"; opacity: songArea.containsMouse ? 0.55 : 0 }
                Text {
                    x: 37; anchors.verticalCenter: parent.verticalCenter
                    text: song.modelData.flag || ""
                    font.pixelSize: 15
                }
                Column {
                    x: 66; anchors.verticalCenter: parent.verticalCenter
                    width: song.width - 66 - 62
                    spacing: 1
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: song.modelData.title
                        color: log.ink
                        font { family: "Special Elite"; pixelSize: 14 }
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: `${song.modelData.their} there · ${song.modelData.mine} here, ${song.modelData.day} · ${song.modelData.station}`
                        color: log.faded
                        font { family: "Archivo"; pixelSize: 11; weight: Font.Medium }
                    }
                }
                MouseArea {   // click a song: back to the station that played it
                    id: songArea
                    anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                    onClicked: { const pos = radio.tune(song.modelData.uuid); log.hide(); log.tuned(pos) }
                }
                Column {   // look it up
                    anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    spacing: 3
                    Repeater {
                        model: [["spotify", "Spotify"], ["youtube", "YouTube"]]
                        Text {
                            required property var modelData
                            anchors.right: parent.right
                            text: modelData[1]
                            color: findArea.containsMouse ? "#8a2a1c" : log.faded
                            font { family: "Archivo"; pixelSize: 11; weight: Font.Medium; underline: true }
                            MouseArea {
                                id: findArea
                                anchors.fill: parent; anchors.margins: -3; hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: radio.findSong(song.modelData.title, parent.modelData[0])
                            }
                        }
                    }
                }
            }
        }

        // ---- passport stamps: one per country heard
        Flickable {
            id: stampPage
            visible: !log.searching && !log.genre && log.tab === "stamps"
            x: 46; y: 100; width: card.width - 58; height: card.height - 106
            clip: true
            contentHeight: stampCol.height + 10
            boundsBehavior: Flickable.StopAtBounds
            Column {
                id: stampCol
                width: stampPage.width
                spacing: 8
                Text {
                    text: radio.stamps.length === 0
                          ? "No stamps yet. Every country you listen to gets stamped on this page."
                          : `${radio.stamps.length} of ${radio.countryCount} countries on the globe heard`
                    width: parent.width; wrapMode: Text.WordWrap
                    color: radio.stamps.length ? log.ink : "#3a3630"
                    font { family: radio.stamps.length ? "Archivo" : "Special Elite"; pixelSize: radio.stamps.length ? 13 : 14
                           weight: Font.Bold }
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    Repeater {
                        model: radio.stamps
                        Item {   // a rubber stamp, each in its own ink and at its own angle
                            id: stamp
                            required property var modelData
                            required property int index
                            readonly property var inks: ["#9b2c22", "#24508a", "#2f6b3a", "#5b3a7a", "#7a4a16"]
                            readonly property color inkc: inks[(modelData.cc.charCodeAt(0) + modelData.cc.charCodeAt(1)) % inks.length]
                            width: 102; height: 68
                            Rectangle {
                                anchors.centerIn: parent
                                width: 96; height: 60; radius: 7
                                rotation: ((stamp.modelData.cc.charCodeAt(1) * 7) % 13) - 6
                                color: "transparent"
                                border { color: stamp.inkc; width: 2 }
                                opacity: 0.82
                                Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 5; color: "transparent"; border { color: stamp.inkc; width: 1 } }
                                Column {
                                    anchors.centerIn: parent
                                    spacing: 2
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        text: stamp.modelData.cc
                                        color: stamp.inkc
                                        font { family: "Stardos Stencil"; pixelSize: 19; weight: Font.Bold; letterSpacing: 2 }
                                    }
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        width: 86; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                        text: stamp.modelData.country
                                        color: stamp.inkc
                                        font { family: "Archivo"; pixelSize: 10; weight: Font.Bold }
                                    }
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        text: stamp.modelData.date
                                        color: stamp.inkc
                                        font { family: "Special Elite"; pixelSize: 10 }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // ---- the list (hand-picked, starred, a genre's stations, or search results)
        ListView {
            id: list
            visible: !log.showGrid && (log.searching || !!log.genre || (log.tab !== "songs" && log.tab !== "stamps"))
            x: 12; y: 100; width: card.width - 24; height: card.height - 104
            clip: true
            model: log.searching || log.genre ? radio.results : log.tab === "starred" ? radio.starred : radio.featured
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 120
            // in a genre: a heads-up that the tag is how the station describes itself, not what's on right now
            header: Item {
                width: ListView.view.width
                height: log.genre && !log.searching ? slip.height + 10 : 0
                visible: height > 0
                Text {   // pencilled note in the margin of the sheet
                    id: slip
                    x: 30; y: 4; width: parent.width - 38
                    wrapMode: Text.WordWrap
                    lineHeight: 1.05
                    text: `Note: these stations call themselves ${log.genre ? log.genre.name : ""}, but they might not be `
                          + "playing it right now. Shows, news and ads happen."
                    color: "#3a3630"
                    font { family: "Special Elite"; pixelSize: 13 }
                }
            }
            delegate: Item {
                id: row
                required property var modelData
                required property int index
                width: ListView.view.width; height: 44
                Rectangle {
                    anchors.fill: parent; anchors.topMargin: 2; anchors.bottomMargin: 2; radius: 6
                    color: log.amber
                    opacity: row.ListView.isCurrentItem ? 0.28 : 0
                }
                Item {   // now playing: a red pencil tick in the margin
                    x: 2; width: 16; height: 12; anchors.verticalCenter: parent.verticalCenter
                    visible: row.modelData.current
                    Rectangle { x: 1; y: 6; width: 6; height: 2.2; radius: 1; rotation: 45; color: "#b8322a" }
                    Rectangle { x: 4; y: 4; width: 11; height: 2.2; radius: 1; rotation: -50; color: "#b8322a" }
                }
                Text {
                    x: 37; anchors.verticalCenter: parent.verticalCenter
                    text: row.modelData.flag || ""
                    font.pixelSize: 18
                }
                Column {
                    x: 66; anchors.verticalCenter: parent.verticalCenter
                    width: row.width - 66 - 60
                    spacing: 1
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: row.modelData.name
                        color: log.ink
                        font { family: "Special Elite"; pixelSize: 16 }
                    }
                    Text {
                        width: parent.width; elide: Text.ElideRight
                        text: [row.modelData.where, row.modelData.label].filter(x => x).join("  ·  ")
                        color: log.faded
                        font { family: "Archivo"; pixelSize: 11; weight: Font.Medium }
                    }
                }
                Text {
                    anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    text: row.modelData.time || ""
                    color: log.faded
                    font { family: "Special Elite"; pixelSize: 13 }
                }
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: list.currentIndex = row.index
                    onClicked: log.tuneAt(row.index)
                }
                // starred: a red pencil star in the margin; click the margin to star / unstar
                Star {
                    x: 21; width: 13; height: 13; anchors.verticalCenter: parent.verticalCenter
                    visible: row.modelData.starred || starArea.containsMouse
                    filled: row.modelData.starred
                    color: row.modelData.starred ? "#b8322a" : "#9a8a70"
                    stroke: 1.3
                }
                MouseArea {
                    id: starArea
                    x: 18; width: 20; height: parent.height
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: list.currentIndex = row.index
                    onClicked: radio.toggleStar(row.modelData.uuid)
                }
            }
        }
    }
}
