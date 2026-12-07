import QtQuick
import QtQuick3D

// The spinnable 3D globe. Drag to spin (with momentum), click a spot to tune there.
// When it comes to rest, `landed(lat, lon)` fires with the point under the needle (the globe's centre).
Item {
    id: root

    property string texture: ""
    property real yaw: 0          // degrees around the poles
    property real pitch: 25       // degrees of tilt; + shows the north
    property real vYaw: 0         // degrees / second
    property real vPitch: 0
    property var marker: null     // {lat, lon} of the tuned station
    property var sun: null        // {lat, lon} where the sun is overhead: the far side is shaded as night
    property bool interactive: true
    readonly property bool moving: drag.active || Math.abs(vYaw) > 1 || Math.abs(vPitch) > 1 || snap.running
    // the person is turning it (drag or a flick's momentum), not an animation to a chosen station
    readonly property bool userMoving: drag.active || ((Math.abs(vYaw) > 1 || Math.abs(vPitch) > 1) && !snap.running)
    property bool armed: false    // only land after the user actually moved the globe

    // --- calibration between the sphere mesh and the equirectangular texture (measured from renders)
    readonly property real lonPhase: 0      // measured: at yaw 0 the 0° meridian faces the camera; +yaw turns the needle west
    readonly property real yawSign: 1
    readonly property real pitchSign: 1

    signal landed(real lat, real lon)
    signal picked(real lat, real lon)

    function wrap(a) { a = (a + 180) % 360; if (a < 0) a += 360; return a - 180 }
    function centreLat() { return pitchSign * pitch }
    function centreLon() { return wrap(-lonPhase - yawSign * yaw) }
    function yawFor(lon) { return wrap(-(lon + lonPhase)) * yawSign }

    // Rotate so (lat, lon) sits under the needle. extraTurns > 0 makes it a showy spin.
    function goTo(lat, lon, extraTurns, ms) {
        vYaw = 0; vPitch = 0; armed = false
        let target = yawFor(lon)
        let d = wrap(target - yaw)
        d += 360 * (extraTurns || 0) * (d >= 0 ? 1 : -1)
        yawAnim.from = yaw; yawAnim.to = yaw + d
        pitchAnim.from = pitch; pitchAnim.to = Math.max(-60, Math.min(60, pitchSign * lat))
        yawAnim.duration = pitchAnim.duration = ms || 700
        snap.restart()
    }

    function surfacePos(lat, lon, r) {
        const phi = lat * Math.PI / 180, th = (lon + lonPhase) * Math.PI / 180
        return Qt.vector3d(r * Math.cos(phi) * Math.sin(th), r * Math.sin(phi), r * Math.cos(phi) * Math.cos(th))
    }

    ParallelAnimation {
        id: snap
        NumberAnimation { id: yawAnim; target: root; property: "yaw"; easing.type: Easing.OutCubic }
        NumberAnimation { id: pitchAnim; target: root; property: "pitch"; easing.type: Easing.OutCubic }
        onFinished: root.yaw = root.wrap(root.yaw)
    }

    // momentum
    FrameAnimation {
        running: !drag.active && !snap.running && (Math.abs(root.vYaw) > 0.01 || Math.abs(root.vPitch) > 0.01)
        onTriggered: {
            const dt = Math.min(frameTime, 0.05)
            root.yaw = root.wrap(root.yaw + root.vYaw * dt)
            root.pitch = Math.max(-60, Math.min(60, root.pitch + root.vPitch * dt))
            const k = Math.exp(-1.6 * dt)
            root.vYaw *= k; root.vPitch *= Math.exp(-4 * dt)
            if (Math.abs(root.vYaw) < 6 && Math.abs(root.vPitch) < 6) {
                root.vYaw = 0; root.vPitch = 0
                if (root.armed) { root.armed = false; root.landed(root.centreLat(), root.centreLon()) }
            }
        }
    }

    View3D {
        id: view
        anchors.fill: parent
        camera: cam
        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.High
        }
        PerspectiveCamera { id: cam; z: 330; fieldOfView: 20; clipNear: 10; clipFar: 1000 }
        DirectionalLight { eulerRotation: Qt.vector3d(-22, -24, 0); brightness: 1.05; color: "#fff1d6" }
        DirectionalLight { eulerRotation: Qt.vector3d(10, 35, 0); brightness: 0.45; color: "#c9d2e0" }

        Node {
            eulerRotation.x: root.pitch
            Node {
                id: earth
                eulerRotation.y: root.yaw
                Model {
                    id: sphere
                    source: "#Sphere"
                    pickable: true
                    materials: PrincipledMaterial {
                        baseColor: root.texture ? "white" : "#a8b89a"
                        baseColorMap: Texture {
                            source: root.texture
                            generateMipmaps: true
                            mipFilter: Texture.Linear
                        }
                        roughness: 0.55
                        metalness: 0.0
                        specularAmount: 0.35
                    }
                }
                Model {   // night: a thin shell over the globe, dark where the sun has set, station lights left glowing
                    id: night
                    visible: !!root.sun && !!root.texture
                    source: "#Sphere"
                    scale: Qt.vector3d(1.003, 1.003, 1.003)
                    pickable: false
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Unshaded
                        sourceBlend: CustomMaterial.SrcAlpha
                        destinationBlend: CustomMaterial.OneMinusSrcAlpha
                        cullMode: Material.BackFaceCulling
                        vertexShader: "night.vert"
                        fragmentShader: "night.frag"
                        property vector3d sunDir: root.sun ? root.surfacePos(root.sun.lat, root.sun.lon, 1) : Qt.vector3d(0, 0, 1)
                        property real strength: 1.0
                        property TextureInput globeTex: TextureInput {
                            texture: Texture { source: root.texture; generateMipmaps: true; mipFilter: Texture.Linear }
                        }
                    }
                }
                Model {
                    id: pin
                    visible: !!root.marker
                    source: "#Sphere"
                    scale: Qt.vector3d(0.045, 0.045, 0.045)
                    position: root.marker ? root.surfacePos(root.marker.lat, root.marker.lon, 50.5) : Qt.vector3d(0, 0, 0)
                    materials: PrincipledMaterial {
                        baseColor: "#ffe6a8"
                        emissiveFactor: Qt.vector3d(1.0, 0.62, 0.2)
                        lighting: PrincipledMaterial.NoLighting
                    }
                }
            }
        }
    }

    DragHandler {
        id: drag
        target: null
        enabled: root.interactive
        property point last
        onActiveChanged: {
            if (active) { snap.stop(); last = centroid.position; root.vYaw = 0; root.vPitch = 0 }
            else {
                root.vYaw = Math.max(-900, Math.min(900, centroid.velocity.x * 0.42))
                root.vPitch = Math.max(-200, Math.min(200, centroid.velocity.y * 0.25))
                root.armed = true
                if (Math.abs(root.vYaw) < 6 && Math.abs(root.vPitch) < 6) {
                    root.vYaw = 0; root.vPitch = 0; root.armed = false
                    root.landed(root.centreLat(), root.centreLon())
                }
            }
        }
        onCentroidChanged: {
            if (!active) return
            const p = centroid.position
            const k = 120 / Math.max(80, root.width)   // degrees per pixel ~ follows the finger
            root.yaw = root.wrap(root.yaw + (p.x - last.x) * k * 1.15)
            root.pitch = Math.max(-60, Math.min(60, root.pitch + (p.y - last.y) * k))
            last = p
        }
    }

    function debugPick(x, y) {   // used by DIAL_PICK to verify uv -> lat/lon
        const r = view.pick(x, y)
        console.log("debugPick", r.objectHit === sphere, r.uvPosition.x.toFixed(3), r.uvPosition.y.toFixed(3),
                    "centre", centreLat().toFixed(1), centreLon().toFixed(1))
    }

    TapHandler {
        enabled: root.interactive
        onTapped: (point) => {
            const r = view.pick(point.position.x, point.position.y)
            if (r.objectHit !== sphere) return
            // measured: u runs west->east from -180°, v runs south->north (v=0 is the south pole)
            const lat = r.uvPosition.y * 180 - 90
            const lon = r.uvPosition.x * 360 - 180
            root.picked(lat, lon)
        }
    }
}
