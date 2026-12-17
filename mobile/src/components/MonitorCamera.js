import React from "react";
import { Platform, View } from "react-native";
import { CameraView } from "expo-camera";

export default function MonitorCamera({ cameraRef, cameraStyle, children, style }) {
  return (
    <View style={style}>
      <CameraView
        ref={cameraRef}
        style={cameraStyle}
        facing="front"
        pictureSize={Platform.OS === "ios" ? "1920x1080" : undefined}
      />
      {children}
    </View>
  );
}
