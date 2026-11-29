#ifndef PORT_PAPER_SHOP_TOKEN_H
#define PORT_PAPER_SHOP_TOKEN_H

#include "common.h"

#ifdef __cplusplus
extern "C" {
#endif

#define ITEM_PAPER_SHOP_TOKEN   0x1F0
#define PAPER_SHOP_TOKEN_FLAG   0x2000

#define PAPER_SHOP_TOKEN_EQUIPPED_TIME_FRAMES (30 * 60 * 60)

s32 Port_PaperShopTokenEnabled(void);
s32 Port_PaperShopTokenEquipped(void);
s32 Port_PaperShopTokenPurchasePrice(s32 price);

void Port_PaperShopTokenTrackChest(s32 entityIndex);
void Port_PaperShopTokenRemoveChest(void);

API_CALLABLE(Port_PaperShopTokenChestSpawnCheck);
API_CALLABLE(Port_PaperShopTokenGrantChest);

#ifdef __cplusplus
}
#endif

#endif
