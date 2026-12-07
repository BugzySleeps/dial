import QtQuick
import QtQuick.Shapes

// A drawn five-point star: a red pencil mark in the log's margin, or radium paint on the dial glass.
// `filled` false draws only the outline (the "click to star" hint).
Shape {
    id: star
    property color color: "#b8322a"
    property bool filled: true
    property real stroke: 1.4
    width: 14; height: 14
    preferredRendererType: Shape.CurveRenderer
    readonly property string path: {
        const cx = width / 2, cy = height / 2 + 0.6, ro = width / 2 - stroke / 2, ri = ro * 0.45
        let d = ""
        for (let i = 0; i < 10; i++) {
            const r = i % 2 === 0 ? ro : ri
            const a = -Math.PI / 2 + i * Math.PI / 5
            d += (i === 0 ? "M " : " L ") + (cx + r * Math.cos(a)).toFixed(2) + " " + (cy + r * Math.sin(a)).toFixed(2)
        }
        return d + " Z"
    }
    ShapePath {
        strokeColor: star.color
        strokeWidth: star.stroke
        fillColor: star.filled ? star.color : "transparent"
        joinStyle: ShapePath.RoundJoin
        PathSvg { path: star.path }
    }
}
