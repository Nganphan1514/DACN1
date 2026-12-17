import React from "react";
import { ActivityIndicator, StyleSheet, TouchableOpacity, View } from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";
import { openNavigationToStop, openNearbyRestStopsMap } from "../services/locationService";

function getCategoryIcon(category) {
  if (category === "fuel") return "flame-outline";
  if (category === "rest_area") return "bed-outline";
  return "cafe-outline";
}

function getCategoryColor(category) {
  if (category === "fuel") return COLORS.caution;
  if (category === "rest_area") return COLORS.safe;
  return COLORS.info;
}

export default function NearbyRestStopsCard({
  stops = [],
  gpsReady = false,
  syncing = false,
  gpsError = "",
  restStopsStale = false,
  drowsyAlertBanner = null,
  onRefreshGps,
}) {
  const error = gpsError || (restStopsStale ? "Nguồn bản đồ chưa trả kết quả cho vị trí này." : "");
  return (
    <View
      style={[
        styles.card,
        drowsyAlertBanner && styles.cardAlert,
      ]}
    >
      {drowsyAlertBanner ? (
        <View style={styles.alertBox} accessibilityRole="alert">
          <Ionicons name="warning" size={22} color={COLORS.danger} />
          <View style={styles.stopDetails}>
            <Text style={styles.alertTitle}>Cảnh báo buồn ngủ</Text>
            <Text style={styles.alertText}>{drowsyAlertBanner}</Text>
          </View>
        </View>
      ) : null}

      <View style={styles.header}>
        <View style={styles.heading}>
          <View style={styles.locationIcon}>
            <Ionicons
              name={gpsReady ? "locate-outline" : "location-outline"}
              size={22}
              color={gpsReady ? COLORS.safe : COLORS.caution}
            />
          </View>
          <Text style={styles.title} accessibilityRole="header">Trạm xăng & trạm nghỉ gần đây</Text>
        </View>

        <TouchableOpacity
          style={styles.refreshBtn}
          accessibilityRole="button"
          accessibilityLabel="Cập nhật GPS"
          onPress={onRefreshGps}
          disabled={syncing}
        >
          {syncing ? (
            <ActivityIndicator size="small" color={COLORS.primary} />
          ) : (
            <>
              <Ionicons name="locate" size={16} color={COLORS.info} />
              <Text style={styles.refreshText}>Cập nhật GPS</Text>
            </>
          )}
        </TouchableOpacity>
      </View>

      {error ? (
        <View style={styles.errorBox}>
          <Ionicons name="location-outline" size={18} color={COLORS.caution} />
          <Text style={styles.errText}>
            {error}{stops.length ? " Đang hiển thị danh sách gần nhất." : ""}
          </Text>
        </View>
      ) : null}
      {!stops.length ? (
        <View>
          <Text style={styles.emptyText}>
            {syncing
              ? "Đang lấy vị trí và tìm điểm nghỉ gần đây..."
              : gpsReady && !error
                ? "Chưa tìm thấy trạm xăng hoặc điểm nghỉ gần vị trí hiện tại."
                : "Bấm 'Cập nhật GPS' để tìm trạm xăng và trạm dừng nghỉ gần vị trí hiện tại."}
          </Text>
          {!syncing && (restStopsStale || gpsError) ? (
            <TouchableOpacity style={[styles.refreshBtn, styles.mapFallback]} onPress={openNearbyRestStopsMap} accessibilityRole="button">
              <Ionicons name="map-outline" size={16} color={COLORS.info} />
              <Text style={styles.refreshText}>Tìm trên Google Maps</Text>
            </TouchableOpacity>
          ) : null}
        </View>
      ) : (
        <View style={styles.stopList}>
          {stops.slice(0, 4).map((stop, idx) => {
            const accent = getCategoryColor(stop.category);
            return (
              <View key={`${stop.name}-${idx}`} style={styles.stopRow}>
                <View style={styles.stopIdentity}>
                  <View style={[styles.iconBox, { backgroundColor: `${accent}20`, borderColor: `${accent}55` }]}>
                    <Ionicons name={getCategoryIcon(stop.category)} size={20} color={accent} />
                  </View>
                  <View style={styles.stopDetails}>
                    <Text style={styles.stopName} numberOfLines={2}>
                      {stop.name}
                    </Text>
                    <Text style={styles.stopMeta}>{stop.category_label || "Điểm dừng"}</Text>
                    <View style={styles.distance}>
                      <Ionicons name="location-outline" size={14} color={COLORS.info} />
                      <Text style={[styles.distanceText, TABULAR_NUMS]}>Cách {stop.distance_km} km</Text>
                    </View>
                  </View>
                </View>

                <TouchableOpacity
                  style={styles.navBtn}
                  accessibilityRole="button"
                  accessibilityLabel={`Chỉ đường đến ${stop.name}`}
                  onPress={() => openNavigationToStop(stop)}
                >
                  <Ionicons name="arrow-redo-outline" size={16} color={COLORS.textPrimary} />
                  <Text style={styles.navBtnText}>Chỉ đường</Text>
                </TouchableOpacity>
              </View>
            );
          })}
          <Text style={styles.stopMeta}>
            {stops[0].source === "osm_snapshot" ? "Dữ liệu bản đồ lưu sẵn · " : ""}
            © OpenStreetMap contributors
          </Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
  },
  cardAlert: {
    borderColor: COLORS.danger,
  },
  header: {
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: 10,
  },
  heading: {
    flexDirection: "row",
    flexGrow: 1,
    flexBasis: 144,
    alignItems: "center",
    gap: 8,
  },
  locationIcon: {
    width: 40,
    height: 40,
    borderRadius: RADIUS.input,
    backgroundColor: COLORS.surfaceElevated,
    alignItems: "center",
    justifyContent: "center",
  },
  title: {
    flex: 1,
    color: COLORS.textPrimary,
    fontSize: 18,
    lineHeight: 26,
    fontWeight: "700",
  },
  refreshBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    minWidth: 114,
    minHeight: 48,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.primaryTint,
  },
  refreshText: {
    color: COLORS.info,
    fontSize: 14,
    lineHeight: 20,
    flexShrink: 1,
    fontWeight: "700",
  },
  mapFallback: { alignSelf: "flex-start", marginTop: 10 },
  alertBox: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    marginBottom: 14,
    padding: 12,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.dangerTint,
    borderWidth: 1,
    borderColor: COLORS.danger,
  },
  alertTitle: { color: COLORS.danger, fontSize: 16, lineHeight: 24, fontWeight: "800" },
  alertText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    marginTop: 2,
  },
  errorBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginTop: 12,
    padding: 10,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.cautionTint,
  },
  errText: { color: COLORS.caution, fontSize: 14, lineHeight: 20, flex: 1 },
  emptyText: {
    color: COLORS.textMuted,
    fontSize: 14,
    marginTop: 12,
    lineHeight: 20,
  },
  stopList: { gap: 8, marginTop: 12 },
  stopRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "flex-end",
    alignItems: "center",
    gap: 10,
    padding: 10,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  stopIdentity: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    flexGrow: 1,
    flexBasis: 142,
  },
  stopDetails: { flex: 1, minWidth: 0 },
  iconBox: {
    width: 38,
    height: 38,
    borderRadius: RADIUS.small,
    borderWidth: 1,
    justifyContent: "center",
    alignItems: "center",
  },
  stopName: {
    color: COLORS.textPrimary,
    fontSize: 15,
    lineHeight: 20,
    fontWeight: "700",
  },
  stopMeta: {
    color: COLORS.textMuted,
    fontSize: 12,
    lineHeight: 18,
    marginTop: 2,
  },
  distance: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 2 },
  distanceText: { color: COLORS.info, fontSize: 12, lineHeight: 18, flexShrink: 1 },
  navBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    minWidth: 48,
    minHeight: 48,
    backgroundColor: COLORS.primaryDark,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: RADIUS.small,
  },
  navBtnText: {
    color: COLORS.textPrimary,
    fontSize: 14,
    lineHeight: 20,
    flexShrink: 1,
    fontWeight: "700",
  },
});
