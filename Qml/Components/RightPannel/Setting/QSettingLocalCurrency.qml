/**************************************************************************
 * This file is part of the Nunchuk software (https://nunchuk.io/)        *
 * Copyright (C) 2020-2022 Enigmo								          *
 * Copyright (C) 2022 Nunchuk								              *
 *                                                                        *
 * This program is free software; you can redistribute it and/or          *
 * modify it under the terms of the GNU General Public License            *
 * as published by the Free Software Foundation; either version 3         *
 * of the License, or (at your option) any later version.                 *
 *                                                                        *
 * This program is distributed in the hope that it will be useful,        *
 * but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 * GNU General Public License for more details.                           *
 *                                                                        *
 * You should have received a copy of the GNU General Public License      *
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.  *
 *                                                                        *
 **************************************************************************/
import QtQuick
import QtQuick.Controls as Controls
import Qt5Compat.GraphicalEffects
import Qt.labs.platform 1.1
import HMIEVENTS 1.0
import NUNCHUCKTYPE 1.0
import QRCodeItem 1.0
import DataPool 1.0
import DRACO_CODE 1.0
import EWARNING 1.0
import "./../../origins"
import "./../../customizes"
import "./../../customizes/Chats"
import "./../../customizes/Texts"
import "./../../customizes/Buttons"
import "../../../../localization/STR_QML.js" as STR

Item {
    Column {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 24
        QText {
            font.family: "Lato"
            font.pixelSize: 28
            font.weight: Font.Bold
            text: STR.STR_QML_742
        }
        Controls.TextField {
            id: search
            objectName: "currencySearch"
            width: 627
            height: 46
            placeholderText: qsTr("Search currency by name or code (e.g. GBP, PLN)")
            selectByMouse: true
            leftPadding: 14
            rightPadding: 50
            font.pixelSize: 16
            color: "#031F2B"
            placeholderTextColor: "#667681"
            background: Rectangle {
                radius: 8
                border.color: search.activeFocus ? "#007C76" : "#C6CFD3"
            }
            Controls.ToolButton {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: "×"
                visible: search.text.length > 0
                Accessible.name: qsTr("Clear search")
                onClicked: { search.clear(); search.forceActiveFocus() }
            }
            onTextChanged: results.positionViewAtBeginning()
            onAccepted: {
                const exact = results.model.find(c => c.currency.toLowerCase() === text.trim().toLowerCase())
                if (exact) ProfileSetting.setCurrency(exact.currency)
                else if (results.count === 1) ProfileSetting.setCurrency(results.model[0].currency)
            }
        }
        ListView {
            id: results
            objectName: "currencyResults"
            width: 627
            height: Math.max(100, parent.height - y - 20)
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Controls.ScrollBar.vertical: Controls.ScrollBar {}
            readonly property string selectedCode: ProfileSetting.currencies[ProfileSetting.currencyIndex]?.currency ?? ""
            model: {
                const term = search.text.trim().toLowerCase()
                return ProfileSetting.currencies.filter(c => c.displayName.toLowerCase().includes(term))
            }
            delegate: Controls.ItemDelegate {
                required property var modelData
                width: results.width - 16
                height: 44
                readonly property bool chosen: modelData.currency === results.selectedCode
                contentItem: Text {
                    text: (chosen ? "✓  " : "") + modelData.displayName
                    color: chosen ? "#00645F" : "#031F2B"
                    font.pixelSize: 16
                    font.bold: chosen
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                }
                background: Rectangle {
                    radius: 6
                    color: parent.chosen ? "#DCF4EF" : parent.hovered ? "#F1F4F5" : "transparent"
                }
                onClicked: ProfileSetting.setCurrency(modelData.currency)
            }
            Text {
                visible: results.count === 0
                text: qsTr("No matching currencies")
                color: "#667681"
                font.pixelSize: 15
            }
        }
    }
}
