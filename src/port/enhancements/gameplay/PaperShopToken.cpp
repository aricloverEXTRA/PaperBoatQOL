#include <array>
#include <cstddef>

#include "port/Engine.h"
#include "port/hooks/Events.h"
#include "port/ShipInit.hpp"
#include "port/ui/cvar_prefixes.h"

extern "C" {
#include "PaperShopToken.h"
#include "common.h"
#include "entity.h"
#include "game_modes.h"
#include "inventory.h"
#include "item_entity.h"
#include "hud_element.h"
#include "port/modding/Items.h"
#include "port/modding/Messages.h"
#include "vars_access.h"

extern EntityList* get_entity_list(void);
}

namespace {

constexpr char kOwner[] = "PaperShopToken";

// Message bytes use the US TTYD message charset. Raw values keep this module
// compilable in every version build.
constexpr u8 MSG_UPPER_A = 0x21;
constexpr u8 MSG_LOWER_A = 0x41;
constexpr u8 MSG_DIGIT_0 = 0x10;
constexpr u8 MSG_SPACE = 0xF7;
constexpr u8 MSG_PERIOD = 0x0E;
constexpr u8 MSG_COMMA = 0x0C;
constexpr u8 MSG_MINUS = 0x0D;
constexpr u8 MSG_COLON = 0x1A;
constexpr u8 MSG_SEMICOLON = 0x1B;
constexpr u8 MSG_EXCLAMATION = 0x01;
constexpr u8 MSG_QUESTION = 0x1F;
constexpr u8 MSG_APOSTROPHE = 0x07;
constexpr u8 MSG_END = 0xFD;

template <size_t N>
constexpr std::array<u8, N> EncodeMessage(const char (&text)[N]) {
    std::array<u8, N> out{};
    size_t pos = 0;

    for (size_t i = 0; i + 1 < N; i++) {
        const char c = text[i];
        u8 encoded;

        if (c >= 'a' && c <= 'z') {
            encoded = MSG_LOWER_A + (c - 'a');
        } else if (c >= 'A' && c <= 'Z') {
            encoded = MSG_UPPER_A + (c - 'A');
        } else if (c >= '0' && c <= '9') {
            encoded = MSG_DIGIT_0 + (c - '0');
        } else {
            switch (c) {
                case ' ':
                    encoded = MSG_SPACE;
                    break;
                case '.':
                    encoded = MSG_PERIOD;
                    break;
                case ',':
                    encoded = MSG_COMMA;
                    break;
                case '-':
                    encoded = MSG_MINUS;
                    break;
                case ':':
                    encoded = MSG_COLON;
                    break;
                case ';':
                    encoded = MSG_SEMICOLON;
                    break;
                case '!':
                    encoded = MSG_EXCLAMATION;
                    break;
                case '?':
                    encoded = MSG_QUESTION;
                    break;
                case '\'':
                    encoded = MSG_APOSTROPHE;
                    break;
                default:
                    encoded = static_cast<u8>(c);
                    break;
            }
        }
        out[pos++] = encoded;
    }

    out[pos++] = MSG_END;
    while (pos < N) {
        out[pos++] = 0;
    }
    return out;
}

constexpr auto sNameBytes = EncodeMessage("Paper Shop Token");
constexpr auto sFullDescBytes = EncodeMessage(
    "All shop purchases cost 0 coins while this badge is equipped! It expires after 30 minutes of equipped time. "
    "Unequip it to pause the timer."
);
constexpr auto sShortDescBytes = EncodeMessage("Free shop purchases.");

s32 sMsgName = 0;
s32 sMsgFullDesc = 0;
s32 sMsgShortDesc = 0;

static const ALIGN_ASSET(2) char sRaster[] = "__OTR__icons/paper_shop_token";
static const ALIGN_ASSET(2) char sPalette[] = "__OTR__icons/paper_shop_token.pal";
static const ALIGN_ASSET(2) char sPaletteDisabled[] = "__OTR__icons/paper_shop_token.disabled.pal";

static HudScript sHudScript = {
    hs_SetVisible
    hs_SetTileSize(HUD_ELEMENT_SIZE_32x32)
    hs_Loop
        HUD_ELEMENT_OP_SetImage, 60, (intptr_t) sRaster, (intptr_t) sPalette, 0, 0,
    hs_Restart
    hs_End
};

static HudScript sHudScriptDisabled = {
    hs_SetVisible
    hs_SetTileSize(HUD_ELEMENT_SIZE_32x32)
    hs_Loop
        HUD_ELEMENT_OP_SetImage, 60, (intptr_t) sRaster, (intptr_t) sPaletteDisabled, 0, 0,
    hs_Restart
    hs_End
};

static ItemScript sItemScript = {
    ITEM_SCRIPT_OP_SetImage, 60, (intptr_t) sRaster, (intptr_t) sPalette, 0, 0,
    ITEM_SCRIPT_OP_Restart,
    ITEM_SCRIPT_OP_End
};

bool sAssetsRegistered = false;
bool sFeatureEnabled = false;
bool sApplied = false;
bool sListenersRegistered = false;
int sFrameListener = -1;
s32 sEquippedFrames = 0;

void RegisterAssets() {
    if (sAssetsRegistered) {
        return;
    }

    sMsgName = Mod_RegisterInlineMessage(kOwner, sNameBytes.data());
    sMsgFullDesc = Mod_RegisterInlineMessage(kOwner, sFullDescBytes.data());
    sMsgShortDesc = Mod_RegisterInlineMessage(kOwner, sShortDescBytes.data());

    ItemData data = {};
    data.nameMsg = sMsgName;
    data.hudElemID = ITEM_PAPER_SHOP_TOKEN;
    data.sortValue = ITEM_PAPER_SHOP_TOKEN;
    data.fullDescMsg = sMsgFullDesc;
    data.shortDescMsg = sMsgShortDesc;
    data.typeFlags = ITEM_TYPE_FLAG_BADGE | ITEM_TYPE_FLAG_ENTITY_FULLSIZE;
    data.moveID = 0;

    Mod_RegisterItem(
        kOwner,
        ITEM_PAPER_SHOP_TOKEN,
        &data,
        reinterpret_cast<const intptr_t(*)[]>(sHudScript),
        reinterpret_cast<const intptr_t(*)[]>(sHudScriptDisabled),
        reinterpret_cast<intptr_t(*)[]>(sItemScript),
        sRaster,
        sPalette
    );
    sAssetsRegistered = true;
}

void RemoveAllTokens() {
    for (s32 i = 0; i < ARRAY_COUNT(gPlayerData.badges) + ARRAY_COUNT(gPlayerData.equippedBadges); i++) {
        if (find_item(ITEM_PAPER_SHOP_TOKEN) < 0 || remove_item(ITEM_PAPER_SHOP_TOKEN) < 0) {
            break;
        }
    }
    for (s16& storedItem : gPlayerData.storedItems) {
        if (storedItem == ITEM_PAPER_SHOP_TOKEN) {
            storedItem = ITEM_NONE;
        }
    }
}

bool IsTimerMode(s32 mode) {
    switch (mode) {
        case GAME_MODE_ENTER_WORLD:
        case GAME_MODE_WORLD:
        case GAME_MODE_CHANGE_MAP:
        case GAME_MODE_PAUSE:
        case GAME_MODE_UNPAUSE:
            return true;
        default:
            return false;
    }
}

void TickTokenTimer() {
    if (!sFeatureEnabled || !IsTimerMode(get_game_mode()) || !is_badge_equipped(ITEM_PAPER_SHOP_TOKEN)) {
        return;
    }

    if (++sEquippedFrames >= PAPER_SHOP_TOKEN_EQUIPPED_TIME_FRAMES) {
        sEquippedFrames = 0;
        RemoveAllTokens();
    }
}

void ClearTokenState() {
    sEquippedFrames = 0;
    RemoveAllTokens();
    clear_global_flag(PAPER_SHOP_TOKEN_FLAG);
    Port_PaperShopTokenRemoveChest();
}

void OnPostSaveFileLoad(IEvent*) {
    sEquippedFrames = 0;
    if (!Port_FeatureInt("enhancements.paper_shop_token", 0)) {
        ClearTokenState();
    }
}

void OnPlayerDataClear(IEvent*) {
    sEquippedFrames = 0;
    clear_global_flag(PAPER_SHOP_TOKEN_FLAG);
    Port_PaperShopTokenRemoveChest();
}

void RegisterListenersOnce() {
    if (sListenersRegistered) {
        return;
    }
    REGISTER_LISTENER(OnPostSaveFileLoad, EVENT_PRIORITY_NORMAL, OnPostSaveFileLoad);
    REGISTER_LISTENER(OnPlayerDataClear, EVENT_PRIORITY_NORMAL, OnPlayerDataClear);
    sListenersRegistered = true;
}

void ApplyFeatureState() {
    RegisterAssets();
    RegisterListenersOnce();

    const bool enabled = Port_FeatureInt("enhancements.paper_shop_token", 0) != 0;
    if (sApplied && enabled == sFeatureEnabled) {
        return;
    }

    sFeatureEnabled = enabled;
    sApplied = true;

    if (enabled) {
        if (sFrameListener < 0) {
            sFrameListener = REGISTER_LISTENER(GameFrameUpdate, EVENT_PRIORITY_NORMAL, [](IEvent*) {
                TickTokenTimer();
            });
        }
        return;
    }

    if (sFrameListener >= 0) {
        UNREGISTER_LISTENER(GameFrameUpdate, sFrameListener);
        sFrameListener = -1;
    }
    ClearTokenState();
}

} // namespace

extern "C" void delete_entity_and_unload_data(s32 entityIndex);

extern "C" s32 Port_PaperShopTokenEnabled(void) {
    return Port_FeatureInt("enhancements.paper_shop_token", 0) != 0;
}

extern "C" s32 Port_PaperShopTokenEquipped(void) {
    return is_badge_equipped(ITEM_PAPER_SHOP_TOKEN) ? 1 : 0;
}

extern "C" s32 Port_PaperShopTokenPurchasePrice(s32 price) {
    if (Port_FeatureInt("enhancements.paper_shop_token", 0) && is_badge_equipped(ITEM_PAPER_SHOP_TOKEN)) {
        return 0;
    }
    return price;
}

extern "C" void Port_PaperShopTokenRemoveChest(void) {
    if (gGameStatusPtr == nullptr || gGameStatusPtr->context != CONTEXT_WORLD) {
        return;
    }

    EntityList* entities = get_entity_list();
    for (s32 i = 0; i < MAX_ENTITIES; i++) {
        Entity* entity = (*entities)[i];
        if (entity == nullptr || entity->blueprint != &Entity_Chest || entity->dataBuf.chest == nullptr) {
            continue;
        }
        if (entity->dataBuf.chest->gameFlagIndex == PAPER_SHOP_TOKEN_FLAG) {
            delete_entity_and_unload_data(i);
        }
    }
}

extern "C" API_CALLABLE(Port_PaperShopTokenChestSpawnCheck) {
    Bytecode* args = script->ptrReadPos;
    const bool shouldSpawn = Port_FeatureInt("enhancements.paper_shop_token", 0) &&
                             !get_global_flag(PAPER_SHOP_TOKEN_FLAG) && find_item(ITEM_PAPER_SHOP_TOKEN) < 0;

    evt_set_variable(script, *args++, shouldSpawn ? true : false);
    return ApiStatus_DONE2;
}

extern "C" API_CALLABLE(Port_PaperShopTokenGrantChest) {
    Bytecode* args = script->ptrReadPos;
    s32 grantedItem = ITEM_NONE;

    if (Port_FeatureInt("enhancements.paper_shop_token", 0)) {
        if (find_item(ITEM_PAPER_SHOP_TOKEN) >= 0) {
            set_global_flag(PAPER_SHOP_TOKEN_FLAG);
            grantedItem = ITEM_PAPER_SHOP_TOKEN;
        } else if (add_item(ITEM_PAPER_SHOP_TOKEN) >= 0) {
            set_global_flag(PAPER_SHOP_TOKEN_FLAG);
            grantedItem = ITEM_PAPER_SHOP_TOKEN;
        }
    }

    evt_set_variable(script, *args++, grantedItem);
    return ApiStatus_DONE2;
}

static RegisterShipInitFunc initPaperShopTokenFunc(
    ApplyFeatureState,
    { CVAR_ENHANCEMENT("PaperShopToken") }
);
