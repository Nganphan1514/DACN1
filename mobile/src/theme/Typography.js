import React from "react";
import { StyleSheet, Text as NativeText, TextInput as NativeTextInput } from "react-native";
import { TYPOGRAPHY } from "./tokens";

export const INTER_FONTS = [{
  fontFamily: TYPOGRAPHY.family,
  fontDefinitions: [{
    path: require("../../assets/fonts/InterVariable.ttf"),
    weight: "100 900",
    style: "normal",
  }],
}];

export function Text({ style, ...props }) {
  return <NativeText {...props} style={[styles.inter, style]} />;
}

export function TextInput({ style, ...props }) {
  return <NativeTextInput {...props} style={[styles.inter, style]} />;
}

const styles = StyleSheet.create({
  inter: { fontFamily: TYPOGRAPHY.family },
});
