import React, { useRef, useState } from "react";
import { Animated, PanResponder, Platform, StyleSheet, View } from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { COLORS, RADIUS } from "../theme/tokens";

const THUMB_SIZE = 48;
const PADDING = 4;
const useNativeDriver = Platform.OS !== "web";

export default function SlideToConfirm({
  label = "Trượt để xác nhận",
  onConfirm,
  color = COLORS.primary,
  disabled = false,
  icon = "chevron-forward",
}) {
  const [trackWidth, setTrackWidth] = useState(0);
  const translateX = useRef(new Animated.Value(0)).current;
  const maxSlide = Math.max(0, trackWidth - THUMB_SIZE - PADDING * 2);

  const panResponder = useRef(null);
  panResponder.current = PanResponder.create({
    onStartShouldSetPanResponder: () => !disabled && maxSlide > 0,
    onMoveShouldSetPanResponder: () => !disabled && maxSlide > 0,
    onPanResponderMove: (_, gesture) => {
      const clamped = Math.max(0, Math.min(gesture.dx, maxSlide));
      translateX.setValue(clamped);
    },
    onPanResponderRelease: (_, gesture) => {
      if (gesture.dx >= maxSlide * 0.78 && maxSlide > 0) {
        Animated.timing(translateX, {
          toValue: maxSlide,
          duration: 120,
          useNativeDriver,
        }).start(() => {
          onConfirm && onConfirm();
          setTimeout(() => {
            Animated.spring(translateX, {
              toValue: 0,
              useNativeDriver,
            }).start();
          }, 400);
        });
      } else {
        Animated.spring(translateX, {
          toValue: 0,
          useNativeDriver,
        }).start();
      }
    },
  });

  return (
    <View
      style={[
        styles.track,
        {
          borderColor: disabled ? COLORS.borderSubtle : color,
          opacity: disabled ? 0.45 : 1,
        },
      ]}
      onLayout={(e) => setTrackWidth(e.nativeEvent.layout.width)}
    >
      <View style={styles.guide} pointerEvents="none">
        <Text style={styles.label} numberOfLines={2}>
          {label}
        </Text>
        <Ionicons name="chevron-forward-circle-outline" size={20} color={COLORS.textMuted} />
      </View>
      <Animated.View
        {...panResponder.current.panHandlers}
        style={[
          styles.thumb,
          { backgroundColor: disabled ? COLORS.textMuted : color, transform: [{ translateX }] },
        ]}
      >
        <View style={styles.thumbIcon} pointerEvents="none">
          <Ionicons name={icon} size={18} color={COLORS.textPrimary} />
        </View>
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  track: {
    height: THUMB_SIZE + PADDING * 2,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.bgCanvas,
    borderWidth: 1,
    justifyContent: "center",
    padding: PADDING,
    overflow: "hidden",
  },
  guide: {
    position: "absolute",
    left: THUMB_SIZE + PADDING * 2,
    right: 10,
    top: 0,
    bottom: 0,
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
  },
  label: {
    flex: 1,
    textAlign: "center",
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 18,
    fontWeight: "700",
  },
  thumb: {
    width: THUMB_SIZE,
    height: THUMB_SIZE,
    borderRadius: RADIUS.input,
    justifyContent: "center",
    alignItems: "center",
  },
  thumbIcon: {
    width: 30,
    height: 30,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.bgCanvas,
    justifyContent: "center",
    alignItems: "center",
  },
});
