const refCheck = (name: string) => availableCommands_[name]

const defaultKeyMappings_: string =
   "? "    +AsC_("showHelp")            +" f "      +AsC_("LinkHints.activate") +
  " j "    +AsC_("scrollDown")          +" x "      +AsC_("removeTab")

export const availableCommands_: { readonly [key in kCName]: CommandsNS.Description } & SafeObject = {
  __proto__: null as never,
  "LinkHints.activate": [ kFgCmd.linkHints, kCxt.fg, 0, { m: HintMode.DEFAULT } ],
  "LinkHints.activateMode": [ kFgCmd.linkHints, kCxt.fg, 0, { m: HintMode.DEFAULT } ],
  removeTab: [ kBgCmd.removeTab, kCxt.bg, 0 ],
  scrollDown: [ kFgCmd.scroll, kCxt.fg, 0 ],
  showHelp: [ kBgCmd.showHelp, kCxt.bg, 1 ]
} satisfies NameMetaMap & SafeObject
