import QtQuick
// a club's logo without the badge ring
Image { property int size: 30; width: size; height: size; asynchronous: true; smooth: true; mipmap: true
        fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(size > 140 ? 512 : 128, size > 140 ? 512 : 128) }
