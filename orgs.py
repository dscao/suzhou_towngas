"""Towngas branch organisations and portal host mappings."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_BASE_URL = "https://www.towngasvcc.com"


@dataclass(frozen=True, slots=True)
class TowngasOrg:
    """Metadata for a Towngas branch company."""

    org_code: str
    org_name: str
    host: str = DEFAULT_BASE_URL


TOWNGAS_ORGS: tuple[TowngasOrg, ...] = (
    TowngasOrg("YH9903", "杭燃海宁"),
    TowngasOrg("10205_SY0105", "双阳长燃天然气有限公司"),
    TowngasOrg("10206_GZL0105", "公主岭长燃天然气有限公司"),
    TowngasOrg("JJ0105", "常州金坛港华燃气有限公司", "https://jintan.towngasvcc.com"),
    TowngasOrg("DA0105", "丹阳港华燃气有限公司", "https://danyang.towngasvcc.com"),
    TowngasOrg("TZ0105", "泰州港华燃气有限公司", "https://taizhou.towngasvcc.com"),
    TowngasOrg("PX0105", "沛县港华燃气有限公司", "https://peixian.towngasvcc.com"),
    TowngasOrg("42", "佛山市禅城能源有限公司", "https://foran6.towngasvcc.com"),
    TowngasOrg("10010121", "佛山市顺德区港华燃气有限公司", "https://foran5.towngasvcc.com"),
    TowngasOrg("442", "佛山市三水能源有限公司", "https://foran4.towngasvcc.com"),
    TowngasOrg("342", "佛山市高明能源有限公司", "https://foran3.towngasvcc.com"),
    TowngasOrg("542", "肇庆佛燃能源有限公司", "https://foran2.towngasvcc.com"),
    TowngasOrg("642", "南雄市佛燃能源有限公司", "https://foran1.towngasvcc.com"),
    TowngasOrg("LK0105", "龙口港华燃气有限公司", "https://longkou.towngasvcc.com"),
    TowngasOrg("XD0105", "成都新都港华燃气有限公司", "https://xindu.towngasvcc.com"),
    TowngasOrg("11108_PC0105", "平昌港华燃气有限公司", "https://pingchang.towngasvcc.com"),
    TowngasOrg("10415_FC0105", "肥城港华燃气有限公司"),
    TowngasOrg("11003_HZ0105", "湖州港华燃气有限公司", "https://huzhou.towngasvcc.com"),
    TowngasOrg("10403_QD0105", "青岛东亿港华燃气有限公司", "https://dongyi.towngasvcc.com"),
    TowngasOrg("10918_TS0105", "铜山港华燃气有限公司"),
    TowngasOrg("10501_BR0105", "北京北燃港华燃气有限公司"),
    TowngasOrg("WI0105", "威海港华燃气有限公司"),
    TowngasOrg("MA0103", "马鞍山博望港华燃气有限公司", "https://bowang.towngasvcc.com"),
    TowngasOrg("MA0107", "马鞍山江北港华燃气有限公司", "https://maanshanjiangbei.towngasvcc.com"),
    TowngasOrg("11501_ML0105", "汨罗港华燃气有限公司"),
    TowngasOrg("10810_WU0105", "芜湖港华燃气有限公司", "https://wuhu.towngasvcc.com"),
    TowngasOrg("12001_LL0105", "陆良港华燃气有限公司"),
    TowngasOrg("10308_YK0105", "营口港华燃气有限公司"),
    TowngasOrg("10424_YX0105", "阳信港华燃气有限公司"),
    TowngasOrg("11001_TX0105", "桐乡港华天然气有限公司"),
    TowngasOrg("1_TA01", "泰安泰山港华燃气有限公司"),
    TowngasOrg("11201_JXFC0105", "丰城港华燃气有限公司"),
    TowngasOrg("11116_MZ0105", "绵竹港华燃气有限公司"),
    TowngasOrg("11121_HQ0105", "绵阳河清港华燃气有限公司"),
    TowngasOrg("11122_YQ0105", "绵竹玉泉港华燃气有限公司"),
    TowngasOrg("10427_WL0105", "五莲港华燃气有限公司"),
    TowngasOrg("JM0105", "青岛中即港华燃气有限公司", "https://zhongji.towngasvcc.com"),
    TowngasOrg("YH0105", "杭州港华燃气有限公司", "https://hangzhou1.towngasvcc.com"),
    TowngasOrg("QY0105", "清远港华燃气有限公司", "https://qingyuan.towngasvcc.com"),
    TowngasOrg("DY0105", "大邑港华燃气有限公司", "https://dayi.towngasvcc.com"),
    TowngasOrg("PS0105", "彭山港华燃气有限公司", "https://pengshan.towngasvcc.com"),
    TowngasOrg("MY0105", "绵阳港华燃气有限公司", "https://mianyang.towngasvcc.com"),
    TowngasOrg("ZS0105", "中山港华燃气有限公司", "https://zhongshan.towngasvcc.com"),
    TowngasOrg("CY0105", "朝阳港华燃气有限公司", "https://chaoyang.towngasvcc.com"),
    TowngasOrg("11111_LZ0105", "乐至港华燃气有限公司", "https://lezhi.towngasvcc.com"),
    TowngasOrg("11109_YC0105", "岳池港华燃气有限公司", "https://yuechi.towngasvcc.com"),
    TowngasOrg("8_PX0105", "蓬溪港华燃气有限公司", "https://pengxi.towngasvcc.com"),
    TowngasOrg("11112_JY0105", "简阳港华燃气有限公司", "https://jianyang.towngasvcc.com"),
    TowngasOrg("11107_CX0105", "苍溪港华燃气有限公司", "https://cangxi.towngasvcc.com"),
    TowngasOrg("11106_WY0105", "威远港华燃气有限公司", "https://weiyuan.towngasvcc.com"),
    TowngasOrg("11113_ZY0105", "资阳港华燃气有限公司", "https://ziyang.towngasvcc.com"),
    TowngasOrg("11101_XJ0105", "新津港华燃气有限公司", "https://xinjin.towngasvcc.com"),
    TowngasOrg("11105_ZJ0105", "中江港华燃气有限公司", "https://zhongjiang.towngasvcc.com"),
    TowngasOrg("11301_DY0105", "广州东永港华燃气有限公司", "https://dongyong.towngasvcc.com"),
    TowngasOrg("QQ0105", "齐齐哈尔港华燃气有限公司", "https://qiqihaer.towngasvcc.com"),
    TowngasOrg("ST0105", "三台港华燃气有限公司", "https://mysantai.towngasvcc.com"),
    TowngasOrg("JL0105", "吉林港华燃气有限公司", "https://jilin.towngasvcc.com"),
    TowngasOrg("10904_SN0105", "睢宁港华燃气有限公司", "https://suining.towngasvcc.com"),
    TowngasOrg("TZ0106", "泰州永安港华燃气有限公司", "https://yongan.towngasvcc.com"),
    TowngasOrg("10805_HS0105", "黄山港华燃气有限公司", "https://huangshan.towngasvcc.com"),
    TowngasOrg("10807_HZ0105", "徽州港华燃气有限公司", "https://huizhou.towngasvcc.com"),
    TowngasOrg("10813_HSTP0105", "太平港华燃气有限公司", "https://taiping.towngasvcc.com"),
    TowngasOrg("11203_ZH0105", "樟树港华燃气有限公司"),
    TowngasOrg("10910_GC0105", "南京高淳港华燃气有限公司", "https://gaochun.towngasvcc.com"),
    TowngasOrg("10414_PY0105", "济南平阴港华燃气有限公司"),
    TowngasOrg("TL0105", "铜陵港华燃气有限公司", "https://tongling.towngasvcc.com"),
    TowngasOrg("11303_SG0105", "韶关港华燃气有限公司"),
    TowngasOrg("ZI0105", "张家港港华燃气有限公司"),
    TowngasOrg("WI0106", "威海港华燃气有限公司文登分公司"),
    TowngasOrg("6_BT01", "包头港华燃气有限公司"),
    TowngasOrg("10416_LY0105", "莱阳港华燃气有限公司"),
    TowngasOrg("10417_ZA0105", "招远港华燃气有限公司"),
    TowngasOrg("11114_CQ0105", "重庆港华燃气有限公司"),
    TowngasOrg("12101_XY0105", "兴义港华燃气有限公司"),
    TowngasOrg("10905_FX0105", "丰县港华燃气有限公司"),
    TowngasOrg("11307_YJ0105", "阳江港华燃气有限公司"),
    TowngasOrg("11601_CT0105", "长汀港华燃气有限公司"),
    TowngasOrg("10422_HY0105", "山东汉岳燃气有限公司"),
    TowngasOrg("584_GL01", "桂林港华燃气有限公司"),
    TowngasOrg("10412_LQ0105", "临朐港华燃气有限公司"),
    TowngasOrg("AQ0105", "安庆港华燃气有限公司", "https://anqing.towngasvcc.com"),
    TowngasOrg("WF0105", "潍坊港华燃气有限公司"),
    TowngasOrg("11313_ZS0106", "中山小榄港华燃气有限公司"),
    TowngasOrg("10804_CZ0105", "池州港华燃气有限公司", "https://chizhou.towngasvcc.com"),
    TowngasOrg("10602_CA0105", "沧县港华燃气有限公司"),
    TowngasOrg("10604_MC0105", "孟村回族自治县港华燃气有限公司"),
    TowngasOrg("10603_YS0105", "盐山港华燃气有限公司"),
    TowngasOrg("10411_CP0105", "茌平港华燃气有限公司"),
    TowngasOrg("10814_CZQY0105", "青阳港华燃气有限公司", "https://qingyang.towngasvcc.com"),
    TowngasOrg("4_XM01", "新密港华燃气有限公司"),
    TowngasOrg("10815_WUJ0105", "芜湖江北港华燃气有限公司", "https://wuhujiangbei.towngasvcc.com"),
    TowngasOrg("10425_BX0105", "博兴港华燃气有限公司"),
    TowngasOrg("11004_SY0105", "松阳港华燃气有限公司"),
    TowngasOrg("11405_LJ0105", "柳州港华燃气有限公司"),
    TowngasOrg("1142", "恩平市佛燃能源有限公司"),
    TowngasOrg("11118_LSJJ0105", "夹江港华燃气有限公司"),
    TowngasOrg("YH9904", "杭燃桐庐"),
    TowngasOrg("330100zj01", "杭燃优家"),
    TowngasOrg("10207_YJ0105", "长春燃气(延吉)有限公司"),
    TowngasOrg("10208_LJ0105", "长春燃气(龙井)有限公司"),
    TowngasOrg("YX0105", "宜兴港华燃气有限公司", "https://yixing.towngasvcc.com"),
    TowngasOrg("10211_CRCBS0105", "长春燃气(长白山保护开发区)有限公司"),
    TowngasOrg("DF0105", "大丰港华燃气有限公司"),
    TowngasOrg("YH9905", "杭燃淳安"),
    TowngasOrg("ANS0105", "溧阳安顺燃气有限公司"),
    TowngasOrg("10204_CRDH0105", "长春燃气(德惠)发展有限公司"),
    TowngasOrg("YH9907", "杭燃建德"),
    TowngasOrg("11120_DS0105", "绵阳三台东昇港华燃气有限公司"),
    TowngasOrg("11211_DE0105", "德安港华燃气有限公司"),
    TowngasOrg("11212_YO0105", "永修港华燃气有限公司"),
    TowngasOrg("11213_GQ0105", "共青城港华燃气有限公司"),
    TowngasOrg("11214_LS0105", "庐山港华燃气有限公司"),
    TowngasOrg("11204_PXJV0105", "萍乡港华燃气有限公司", "https://pingxiang.towngasvcc.com"),
    TowngasOrg("11215_GKJV0105", "萍乡高坑工业煤气有限公司"),
    TowngasOrg("10201_CC0105", "长春燃气股份有限公司"),
    TowngasOrg("10201_CC0106", "长春燃气股份有限公司（东部分区）"),
    TowngasOrg("10201_CC0107", "长春燃气股份有限公司（南部分区）"),
    TowngasOrg("10201_CC0108", "长春燃气股份有限公司（西部分区）"),
    TowngasOrg("10201_CC0109", "长春燃气股份有限公司（北部分区）"),
    TowngasOrg("10201_CC0110", "长春燃气股份有限公司（净月分区）"),
    TowngasOrg("10201_CC0111", "长春燃气股份有限公司（新区分区）"),
    TowngasOrg("10315_QHD0105", "秦皇岛港华燃气有限公司", "https://qinhuangdao.towngasvcc.com"),
    TowngasOrg("10601_JX0105", "景县港华燃气有限公司"),
    TowngasOrg("11305_GZ0105", "广州港华燃气有限公司"),
    TowngasOrg("1042", "云浮市佛燃天然气有限公司"),
    TowngasOrg("10102_AA0105", "齐齐哈尔港华燃气有限公司（昂昂溪区）"),
    TowngasOrg("10304_BX0105", "本溪港华燃气有限公司（主城区）"),
    TowngasOrg("10304_BX0106", "本溪港华燃气有限公司（沈本新城）"),
    TowngasOrg("10304_BX0107", "本溪港华燃气有限公司（桥北钢铁园）"),
    TowngasOrg("10304_BX0108", "本溪港华燃气有限公司（太子河新城）"),
    TowngasOrg("10304_BX0109", "本溪港华燃气有限公司（本溪新区）"),
    TowngasOrg("10304_BX0110", "本溪港华燃气有限公司（平山区）"),
    TowngasOrg("LX_JN0105", "济南港华燃气有限公司"),
    TowngasOrg("644_00647", "忻城港华燃气有限公司"),
    TowngasOrg("643_00646", "平南港华燃气有限公司"),
    TowngasOrg("11401_GXZS0105", "钟山港华"),
    TowngasOrg("645_00648", "扶绥港华燃气有限公司"),
    TowngasOrg("11406_PL0105", "平乐港华燃气"),
    TowngasOrg("HYSW_WU0105", "芜湖华衍水务有限公司"),
    TowngasOrg("YH2001", "杭州余杭港华燃气有限公司"),
    TowngasOrg("10319_JP0105", "建平港华燃气有限公司"),
    TowngasOrg("10312_SHY0105", "沈阳港华燃气有限公司"),
    TowngasOrg("10103_FQ0105", "齐齐哈尔港华富拉尔基分公司"),
    TowngasOrg("10311_DLLS0105", "大连旅顺港华燃气有限公司"),
    TowngasOrg("10317_WFD0105", "大连瓦房店港华燃气有限公司"),
    TowngasOrg("11124_PSJB0105", "眉山市彭山港华金碧燃气有限公司"),
    TowngasOrg("10423_FT0105", "青岛福泰港华燃气有限公司"),
    TowngasOrg("11216_WGS0105", "萍乡武功山港华燃气有限公司"),
    TowngasOrg("10202_GZL0105", "公主岭港华燃气有限公司"),
    TowngasOrg("10306_LNFX0105", "阜新港华燃气有限公司"),
    TowngasOrg("10316_XQ0105", "新邱港华燃气有限公司"),
    TowngasOrg("11202_XS0105", "修水港华燃气有限公司"),
    TowngasOrg("11902_DM0105", "达茂港华"),
    TowngasOrg("11209_YF0105", "宜丰港华燃气有限公司", "https://yifeng.towngasvcc.com"),
    TowngasOrg("11207_WN0105", "武宁港华燃气有限公司"),
    TowngasOrg("11206_JIJ0105", "九江港华燃气有限公司"),
    TowngasOrg("10309_AS0105", "鞍山港华"),
    TowngasOrg("10313_BP0105", "北票港华"),
    TowngasOrg("10314_KZ0105", "喀左港华燃气有限公司"),
    TowngasOrg("11205_JIX0105", "江西港华"),
    TowngasOrg("10816_AQWJ0105", "皖江港华"),
    TowngasOrg("10607_HBCD0105", "河北承德天然气有限公司"),
    TowngasOrg("10605_HBJT0105", "石家庄建投天然气有限公司"),
    TowngasOrg("WF0116", "潍坊港华燃气(潍州港华)"),
    TowngasOrg("10619_HBRY0105", "饶阳建投天然气有限公司"),
    TowngasOrg("10617_HBHS0105", "衡水建投"),
    TowngasOrg("10620_HBAP0105", "河北省天然气有限责任公司安平分公司"),
    TowngasOrg("10421_NY0105", "宁阳港华燃气有限公司"),
    TowngasOrg("10320_CYX0105", "朝阳港华（朝阳县分公司）"),
    TowngasOrg("3_ZB02", "淄博市煤气有限公司"),
    TowngasOrg("2_ZB01", "淄博国能燃气有限公司"),
    TowngasOrg("SU0105", "苏州港华燃气有限公司", "https://suzhou.towngasvcc.com"),
    TowngasOrg("WJ0105", "吴江港华燃气有限公司", "https://wujiang.towngasvcc.com"),
    TowngasOrg("MA0105", "马鞍山港华燃气有限公司", "https://maanshan.towngasvcc.com"),
    TowngasOrg("XZ0105", "徐州港华燃气有限公司", "https://xuzhou.towngasvcc.com"),
    TowngasOrg("10307_TI0101", "铁岭港华燃气有限公司"),
    TowngasOrg("10307_TI0102", "铁岭港华燃气有限公司（开原区）"),
    TowngasOrg("10307_TI0103", "铁岭港华燃气有限公司（清河区）"),
    TowngasOrg("10307_TI0104", "铁岭港华燃气有限公司（铁岭县）"),
    TowngasOrg("10307_TI0105", "铁岭港华燃气有限公司（专用车基地）"),
    TowngasOrg("WF0114", "潍坊港华燃气有限公司(潍城城郊)"),
    TowngasOrg("WF0106", "潍坊港华燃气有限公司(奎文)"),
    TowngasOrg("WF0107", "潍坊港华燃气有限公司(潍城)"),
    TowngasOrg("WF0108", "潍坊港华燃气有限公司(寒亭)"),
    TowngasOrg("WF0109", "潍坊港华燃气有限公司(滨海)"),
    TowngasOrg("WF0110", "潍坊港华燃气有限公司(峡山)"),
    TowngasOrg("WF0111", "潍坊港华燃气有限公司(昌乐朱刘)"),
    TowngasOrg("WF0112", "潍坊港华燃气有限公司(昌乐营丘)"),
    TowngasOrg("WF0113", "潍坊港华燃气有限公司(经开)"),
    TowngasOrg("QJ0105", "吉林省清洁能源开发利用有限公司"),
    TowngasOrg("YH9906", "杭燃临安"),
    TowngasOrg("10209_TM0105", "长春燃气(图们)有限公司"),
    TowngasOrg("10318_DL0105", "大连德泰港华燃气有限公司"),
    TowngasOrg("NJMQJ", "南江名气家"),
    TowngasOrg("37030064", "淄博港华燃气有限公司"),
    TowngasOrg("YH9901", "杭燃杭天"),
    TowngasOrg("YH9902", "杭燃钱江"),
    TowngasOrg("10210_HC0105", "长春燃气(珲春)有限公司"),
    TowngasOrg("AG0105", "安国保险经纪外拓渠道"),
)

ORGS_BY_CODE: dict[str, TowngasOrg] = {org.org_code: org for org in TOWNGAS_ORGS}
_ORGS_BY_CODE_LOWER: dict[str, TowngasOrg] = {
    org.org_code.lower(): org for org in TOWNGAS_ORGS
}


def normalize_org_code(org_code: str) -> str:
    """Return canonical orgCode while preserving case-sensitive codes."""
    cleaned = org_code.strip()
    if not cleaned:
        return ""
    matched = _ORGS_BY_CODE_LOWER.get(cleaned.lower())
    return matched.org_code if matched is not None else cleaned


def get_org(org_code: str) -> TowngasOrg | None:
    """Look up a branch organisation by orgCode."""
    cleaned = org_code.strip()
    return ORGS_BY_CODE.get(cleaned) or _ORGS_BY_CODE_LOWER.get(cleaned.lower())


def get_org_host(org_code: str) -> str:
    """Return the portal base URL for the given orgCode."""
    org = get_org(org_code)
    return (org.host if org is not None else DEFAULT_BASE_URL).rstrip("/")


def get_org_name(org_code: str) -> str:
    """Return the friendly company name for the given orgCode."""
    org = get_org(org_code)
    return org.org_name if org is not None else org_code.strip()


def build_wechat_client_id(org_code: str) -> str:
    """Derive the default WeChat H5 clientid from orgCode (stripping underscores)."""
    canonical = normalize_org_code(org_code).replace("_", "")
    return f"pe92a8wechat{canonical}" if canonical else "pe92a8wechatSU0105"
