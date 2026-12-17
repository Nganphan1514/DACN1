import React, { useEffect, useRef } from "react";
import { Animated, Easing, Platform, StyleSheet, View } from "react-native";
import { COLORS, RADIUS } from "../theme/tokens";

export default function SkeletonCard({ height = 110, style }) {
  const pulse = useRef(new Animated.Value(0.55)).current;

  useEffect(() => {
    const timing = { duration: 950, easing: Easing.inOut(Easing.ease), useNativeDriver: Platform.OS !== "web" };
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulse, { ...timing, toValue: 1 }),
        Animated.timing(pulse, { ...timing, toValue: 0.55 }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [pulse]);

  return (
    <View style={[styles.card, { height }, style]}>
      <Animated.View style={[styles.placeholder, { opacity: pulse }]}>
        <View style={styles.header}>
          <View style={[styles.block, styles.icon]} />
          <View style={[styles.block, styles.title]} />
        </View>
        <View style={[styles.block, styles.detail]} />
        <View style={[styles.block, styles.meta]} />
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  placeholder: {
    flex: 1,
    justifyContent: "space-between",
  },
  header: { flexDirection: "row", alignItems: "center", gap: 10 },
  block: { borderRadius: RADIUS.small, backgroundColor: COLORS.surfaceElevated },
  icon: { width: 30, height: 30 },
  title: { width: "48%", height: 14 },
  detail: { width: "86%", height: 11 },
  meta: { width: "33%", height: 9 },
});
