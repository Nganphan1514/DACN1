import React, { useEffect, useRef } from "react";
import { Animated, Platform, StyleSheet, View } from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { COLORS, RADIUS } from "../theme/tokens";

const useNativeDriver = Platform.OS !== "web";

export default function ToastBanner({ toast, onHide }) {
  const opacity = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (!toast?.message) return;
    Animated.timing(opacity, { toValue: 1, duration: 200, useNativeDriver }).start();
    const timer = setTimeout(() => {
      Animated.timing(opacity, { toValue: 0, duration: 220, useNativeDriver }).start(() => {
        onHide && onHide();
      });
    }, 3400);
    return () => clearTimeout(timer);
  }, [toast, onHide, opacity]);

  if (!toast?.message) return null;

  const isError = toast.type === "error";
  const isWarn = toast.type === "warning";
  const accent = isError ? COLORS.danger : isWarn ? COLORS.caution : COLORS.safe;
  const tint = isError ? COLORS.dangerTint : isWarn ? COLORS.cautionTint : COLORS.safeTint;
  const icon = isError ? "alert-circle" : isWarn ? "warning" : "checkmark-circle";

  return (
    <Animated.View style={[styles.wrap, { opacity, borderStartColor: accent }]}>
      <View style={[styles.iconBox, { backgroundColor: tint }]}>
        <Ionicons name={icon} size={20} color={accent} />
      </View>
      <Text style={styles.text} numberOfLines={3}>
        {toast.message}
      </Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    position: "absolute",
    top: 12,
    left: 16,
    right: 16,
    zIndex: 999,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    backgroundColor: COLORS.surfaceElevated,
    borderRadius: RADIUS.button,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    borderStartWidth: 3,
    paddingHorizontal: 12,
    paddingVertical: 10,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.36,
    shadowRadius: 16,
    elevation: 8,
  },
  iconBox: {
    width: 34,
    height: 34,
    borderRadius: RADIUS.small,
    alignItems: "center",
    justifyContent: "center",
  },
  text: { color: COLORS.textPrimary, fontSize: 14, fontWeight: "600", flex: 1, lineHeight: 20 },
});
