import veins.modules.messages.BaseFrame1609_4;
namespace veins;
// protocol P frame: ptype 0 = hello (bitmap = messages held), 1 = data (mid, hop)
packet ShieldMsg extends BaseFrame1609_4 {
    int ptype = 0;
    int mid = 0;
    int hop = 0;
    int bitmap = 0;
}
