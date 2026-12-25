// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.plasma.plasma5support as Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    readonly property bool vertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool panel: vertical || Plasmoid.formFactor === PlasmaCore.Types.Horizontal
    readonly property string engine: decodeURIComponent(Qt.resolvedUrl("../bin/dw-engine").toString().replace(/^file:\/\//, ""))
    // KProcess accepts shell syntax here. Quote the single package-owned path.
    // No text from the user, data engine or decoration is a command.
    readonly property string command: "'" + engine.replace(/'/g, "'\\''") + "' --panel"
    property int cpu: -1
    property int memory: -1
    property bool failed: false
    function textFor(value) { return value < 0 ? "—" : value + "%" }
    readonly property string summary: "CPU " + textFor(cpu) + "   RAM " + textFor(memory)
    toolTipMainText: Plasmoid.title
    toolTipSubText: failed ? "dw-engine · ⚠" : summary
    preferredRepresentation: panel ? compactRepresentation : fullRepresentation
    Support.DataSource {
        engine: "executable"
        interval: 2500
        connectedSources: root.visible ? [root.command] : []
        onNewData: function(source, data) {
            if (source !== root.command || data["exit code"] === undefined) return
            const pair = /^CPU\s+(\d{1,3})%\s+RAM\s+(\d{1,3})%$/.exec((data.stdout || "").trim())
            root.failed = data["exit code"] !== 0 || !pair
            root.cpu = root.failed ? -1 : Number(pair[1])
            root.memory = root.failed ? -1 : Number(pair[2])
        }
    }
    compactRepresentation: PC.ToolButton {
        text: root.vertical ? root.textFor(root.cpu) + "\n" + root.textFor(root.memory) : root.summary
        Accessible.name: root.summary
        Layout.minimumWidth: root.vertical ? Kirigami.Units.iconSizes.small : implicitWidth
        Layout.minimumHeight: root.vertical ? implicitHeight : Kirigami.Units.iconSizes.small
        onClicked: root.expanded = !root.expanded
    }
    fullRepresentation: ColumnLayout {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 9
        Layout.minimumHeight: Kirigami.Units.gridUnit * 6
        Layout.preferredWidth: Kirigami.Units.gridUnit * 14
        Layout.preferredHeight: Kirigami.Units.gridUnit * 8
        spacing: Kirigami.Units.smallSpacing
        Repeater {
            model: ["CPU", "RAM"]
            delegate: ColumnLayout {
                id: row
                required property int index
                required property string modelData
                readonly property int percent: index === 0 ? root.cpu : root.memory
                Layout.fillWidth: true
                RowLayout {
                    PC.Label { text: row.modelData; Layout.fillWidth: true }
                    PC.Label { text: root.textFor(row.percent); font.bold: true }
                }
                PC.ProgressBar {
                    Layout.fillWidth: true
                    from: 0
                    to: 100
                    value: Math.max(0,row.percent)
                    Accessible.name: row.modelData + " " + root.textFor(row.percent)
                }
            }
        }
        PC.Label { visible: root.failed; text: "⚠ dw-engine" }
    }
}
