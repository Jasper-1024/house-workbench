from tj_house_pipeline.fang_parsing import (
    derive_fang_album_image_candidate_urls,
    derive_floorplan_candidate_urls,
    parse_fang_album_html,
    parse_fang_delivery_detail_html,
    parse_fang_detail_html,
    parse_fang_floorplan_detail_html,
    parse_fang_fangyuan_overview_html,
    parse_fang_mobile_building_sales_html,
    parse_fang_mobile_floorplan_detail_html,
    parse_fang_room_matrix_html,
    parse_fang_yfyj_html,
)


DETAIL_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>格调观麟花园Ⅱ期-天津格调观麟花园Ⅱ期楼盘详情-天津房天下</title>
    <meta
      name="Description"
      content="天津房天下为您提供格调观麟花园Ⅱ期03月房价待定位于南开天拖商圈，楼盘地址是南开区鞍山西道与红旗路交口，占地面积20786㎡平方米，格调观麟花园Ⅱ期普通住宅产权为70年,商业产权为40年，由天津泰达建设集团有限公司负责开发"
    />
  </head>
  <body>
    <script>
      var ubp = {"vwn.buildcategory":"板楼", "vwn.fixstatus":"带装修"};
      pageConfig.publicConfig = { city: '天津', newcode: '1110130011', address:'南开区鞍山西道与红旗路交口', price:'', urlPath:'//tj.newhouse.fang.com/loupan/1110130011' };
      pageConfig.district = '南开';
      pageConfig.operastion = '普通住宅,商业';
      pageConfig.salestatus = '在售';
      pageConfig.newcode = '1110130011';
    </script>
    <div class="layout_con">
      <ul class="clearfix">
        <li>
          <div class="layout_img">
            <a href="/loupan/1110130011/photo/d_house_130876.htm" target="_blank">
              <img src="//imgwcs2.soufunimg.com/viewimage/house/2024_04/25/43163337-0e16-470b-a335-b8613c0b4bf7/262x262.jpg?t=1" />
              <div class="tag_img"><span class="icon_bq yellow">待售</span></div>
            </a>
            <p class="text_js">格调观麟花园Ⅱ期高层100平米A1户型</p>
          </div>
          <div class="layout_text">
            <div class="txt-left">
              <h3>3室2厅1厨1卫</h3>
              <p class="layout_tag clearfix"><span>南北通透</span><span>户型方正</span></p>
              <p class="measure_area"><span>建面 100㎡</span></p>
            </div>
          </div>
        </li>
        <li>
          <div class="layout_img">
            <a href="/loupan/1110130011/photo/d_house_136736.htm" target="_blank">
              <img src="//loupanw.soufunimg.com/viewimage/housepic/20260226/8886050e-8565-4d67-9fd6-0c00afa00f13/262x262.jpg?t=1" />
            </a>
            <p class="text_js">格调观麟花园Ⅱ期二期高层110㎡</p>
          </div>
          <div class="layout_text">
            <div class="txt-left">
              <h3>3室2厅1厨2卫</h3>
              <p class="layout_tag clearfix"><span>南北通透</span><span>三开间朝南</span></p>
              <p class="measure_area"><span>建面 110㎡</span></p>
            </div>
          </div>
        </li>
      </ul>
    </div>
    <table>
      <tr><td>格调观麟花园Ⅱ期交房时间</td></tr>
      <tr><td>交房时间</td><td>交房详情</td></tr>
      <tr><td>2027-03-31</td><td>预计2027年3月交房</td></tr>
    </table>
    <ul class="information">
      <li>
        <div class="list-left">交房时间：</div>
        <div class="list-right">预计2027年3月交房<a href="//tj.newhouse.fang.com/loupan/1110130011/dongtai/5_1/">[交房时间详情]</a></div>
      </li>
    </ul>
  </body>
</html>
"""


YFYJ_HTML = """
<div class="yfyj_con">
  <ul class="clearfix">
    <li>
      <a href="/loupan/1110130011/fangyuan.htm?dongid=101828" class="tit_yfyj">4#-1单元-25-2501<i></i></a>
      <p class="info_yfyj"><span>3室2厅2卫</span><span>建面121.54㎡</span></p>
      <p class="info_yfyj"><span>46097元/平方米</span></p>
      <p class="tag_yfyj"><span>未售</span></p>
    </li>
    <li>
      <a href="/loupan/1110130011/fangyuan.htm?dongid=101825" class="tit_yfyj">1#-1单元-25-2502<i></i></a>
      <p class="info_yfyj"><span>3室2厅1卫</span><span>建面102.22㎡</span></p>
      <p class="info_yfyj"><span>44010元/平方米</span></p>
      <p class="tag_yfyj"><span>未售</span></p>
    </li>
  </ul>
</div>
"""


ROOM_MATRIX_HTML = """
<div class="info_list_ld">
  <div class="list_ld swiper">
    <ul class="clearfix swiper-wrapper">
      <li class="swiper-slide" dongid="101980">
        <div class="text_mid"><h3>津铁格调罗宁花园2#</h3></div>
      </li>
      <li class="swiper-slide on" dongid="167779">
        <div class="text_mid">
          <h3>津铁格调罗宁花园15#</h3>
          <p>2个单元 70户 共18层</p>
        </div>
      </li>
    </ul>
  </div>
</div>
<ul class="list_fj_tag clearfix">
  <li style="color:#FFCC99"><i style="background:#FFCC99"></i>受理</li>
  <li style="color:#FF0000"><i style="background:#FF0000"></i>已售</li>
  <li style="color:#33CC00"><i style="background:#33CC00"></i>未售</li>
</ul>
<div class="fj_lp_table clearfix">
  <div id="left_div">
    <div id="left_div2">
      <table id="left_table2">
        <tbody>
          <tr><td></td></tr>
          <tr><td>18层</td></tr>
          <tr><td>17层</td></tr>
        </tbody>
      </table>
    </div>
  </div>
  <div id="right_div">
    <div id="right_div2">
      <table id="right_table2">
        <tbody>
          <tr>
            <td colspan="2">1单元</td>
            <td colspan="2">2单元</td>
          </tr>
          <tr>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_368.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1801</h4>
                <p class="info_mj">89.65㎡</p>
                <p class="info_jg">32110</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_369.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1802</h4>
                <p class="info_mj">102.98㎡</p>
                <p class="info_jg">32939</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_403.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1801</h4>
                <p class="info_mj">102.98㎡</p>
                <p class="info_jg">33160</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#FF0000">
              <a class="info_ld" data-href="/loupan/1110130049/167779_404.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>已售</span></p>
                <h4>1802</h4>
                <p class="info_mj">89.65㎡</p>
                <p class="info_jg">32331</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
          </tr>
          <tr>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_366.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1701</h4>
                <p class="info_mj">89.65㎡</p>
                <p class="info_jg">32110</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_367.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1702</h4>
                <p class="info_mj">102.98㎡</p>
                <p class="info_jg">32939</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_401.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1701</h4>
                <p class="info_mj">102.98㎡</p>
                <p class="info_jg">33160</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
            <td style="background:#33CC00">
              <a class="info_ld" data-href="/loupan/1110130049/167779_402.htm" href="javascript:void(0);">
                <p class="ld_tag"><span>未售</span></p>
                <h4>1702</h4>
                <p class="info_mj">89.65㎡</p>
                <p class="info_jg">32331</p>
                <p class="info_jg"><b></b></p>
              </a>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</div>
<p class="more_table">
  <a href="javascript:void(0);" id="lookallhouse">本楼盘共386套房源，查看全部</a>
</p>
"""


FANGYUAN_OVERVIEW_HTML = """
<div class="">
  <div class="info_list_ld">
    <div class="list_ld swiper">
      <ul class="clearfix swiper-wrapper">
        <li class="swiper-slide on" dongid="101990">
          <div class="text_mid"><h3>津铁格调罗宁花园5#</h3></div><i></i>
        </li>
        <li class="swiper-slide" dongid="101980">
          <div class="text_mid"><h3>津铁格调罗宁花园2#</h3></div><i></i>
        </li>
        <li class="swiper-slide" dongid="167779">
          <div class="text_mid"><h3>津铁格调罗宁花园15#</h3></div><i></i>
        </li>
      </ul>
    </div>
    <a href="javascript:void(0)" class="btn_ld_left">按钮</a>
    <a href="javascript:void(0)" class="btn_ld_right">按钮</a>
  </div>
  <ul class="list_fj_tag clearfix">
    <li style="color:#FFCC99"><i style="background:#FFCC99"></i>受理</li>
    <li style="color:#FF0000"><i style="background:#FF0000"></i>已售</li>
    <li style="color:#33CC00"><i style="background:#33CC00"></i>未售</li>
  </ul>
  <div class="fj_lp_table clearfix"></div>
  <p class="more_table"><a href="javascript:void(0);" id="lookallhouse">本楼盘共386套房源，查看全部</a></p>
</div>
"""


ALBUM_HTML = """
<!DOCTYPE html>
<html>
  <body>
    <script>
      pageConfig.publicConfig = { city: '天津', newcode: '1110130049', urlPath:'//tj.newhouse.fang.com/loupan/1110130049' };
      pageConfig.type='904';
      pageConfig.newcode='1110130049';
    </script>
    <dl class="by_list">
      <dd class="clearfix dd dd_on">
        <a href="//tj.newhouse.fang.com/loupan/1110130049/photo/list_904.htm"><span>效果图</span><em>2</em></a>
      </dd>
      <dd class="clearfix dd">
        <a href="//tj.newhouse.fang.com/loupan/1110130049/photo/list_903.htm"><span>实景图</span><em>1</em></a>
      </dd>
      <dd class="clearfix dd">
        <a href="//tj.newhouse.fang.com/loupan/1110130049/photo/list_900.htm"><span>户型</span><em>4</em></a>
      </dd>
    </dl>
    <div class="big_img">
      <img class="bigImg" src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/1400x1050.jpg?t=1" />
      <img class="bigImg" src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/bbb/1400x1050.png?t=1" />
    </div>
    <ul class="small_img">
      <li class="thumb"><img src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/148x110.jpg?t=1" /></li>
      <li class="thumb"><img src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/bbb/148x110.png?t=1" /></li>
    </ul>
    <ul class="xc_list">
      <li class="xc_img_list">
        <a href="/loupan/1110130049/photo/d_other_1.htm">
          <img src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/174x116.jpg?t=1" />
        </a>
        <p>鸟瞰图</p>
      </li>
      <li class="xc_img_list">
        <a href="/loupan/1110130049/photo/d_other_2.htm">
          <img src="//imgwcs2.soufunimg.com/viewimage/house/2024_12/25/bbb/174x116.png?t=1" />
        </a>
        <p>园林效果图</p>
      </li>
    </ul>
  </body>
</html>
"""


PANORAMA_ALBUM_HTML = """
<!DOCTYPE html>
<html>
  <body>
    <script>
      pageConfig.publicConfig = { city: '天津', newcode: '1110131565', urlPath:'//tj.newhouse.fang.com/loupan/1110131565' };
      pageConfig.type='999';
      pageConfig.newcode='1110131565';
    </script>
    <dl class="by_list">
      <dd class="clearfix dd dd_on">
        <a href="//tj.newhouse.fang.com/loupan/1110131565/photo/list_999.htm"><span>360全景看房</span><em>2</em></a>
      </dd>
    </dl>
    <div class="big_img quanjing_kf HD_bigimg">
      <iframe class="imgUrl" src="https://vr.fang.com/design/vr/decoration/xf/100805/100806?city=天津&newcode=1110131565"></iframe>
      <iframe class="imgUrl" src="https://vr.fang.com/design/vr/decoration/xf/100801/100802?city=天津&newcode=1110131565"></iframe>
    </div>
    <ul class="by_img_list">
      <li class="thumb img_on"><a href="javascript:void(0);"><img src="//vr360img.soufunimg.com/viewimage/aidesign/2026/02/08/vr/4249a7868072467c8f3bfda0e5a06aae/pano_f/148x110.jpg?t=1" /></a></li>
      <li class="thumb"><a href="javascript:void(0);"><img src="//vr360img.soufunimg.com/viewimage/aidesign/2026/02/08/vr/081166d2694f413b8d93813a08e24247/pano_f/148x110.jpg?t=1" /></a></li>
    </ul>
  </body>
</html>
"""


FLOORPLAN_DETAIL_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>天津津铁格调罗宁花园3室2厅2卫1厨89.00㎡户型图-天津房天下</title>
    <meta
      name="Description"
      content="天津房天下为您提供津铁格调罗宁花园3室2厅2卫1厨89.00㎡户型图，小高89平米A户型户型及户型总价、销售状态等详情信息，找津铁格调罗宁花园3室2厅2卫1厨户型图就上房天下！"
    />
  </head>
  <body>
    <h1>津铁格调罗宁花园</h1>
    <h2>小高89平米A户型</h2>
    <div class="information_li pl10" id="biaoqian">
      <div class="biaoqian1">
        <a class="red" href="javascript:void(0);">南北通透</a>
        <a class="yellow" href="javascript:void(0);">全明格局</a>
      </div>
    </div>
    <div class="information_li pl10"><h3 class="fl">居  室：</h3><span id="jushi">3室2厅2卫1厨</span></div>
    <div class="information_li pl10"><h3 class="fl">建筑面积：</h3><span class="fl" id="mianji_j"> 89 ㎡ </span></div>
    <div class="information_li pl10"><h3 class="fl">销售状态：</h3><span class="fl">在售</span></div>
    <div class="information_li pl10" style="height:auto;margin-bottom:20px;">
      <h3 class="fl">户型分布</h3>
      <p class="fl teshu rel" id="fenbu" title="1#、2#、15#、14#"> 1#、2#、15#、14# </p>
    </div>
    <div class="information_li pl10 totalPrice">
      <h3 class="fl">参考总价：</h3>
      <span class="fl" id="zongjia"><b class="redff3">250-270</b>万元/套</span>
    </div>
    <div id="oImagediv">
      <img id="oImage" src="//imgwcs2.soufunimg.com/viewimage/huxing/2024_09/12/demo/748x600.png?t=1" />
    </div>
    <ul class="by_img_list my_ul clearfix" id="gaoqinglist">
      <li class="img_on no_video" data-hximgurl="//imgwcs2.soufunimg.com/viewimage/huxing/2024_09/12/demo/124x82.png?t=1" data-id="0" data-imgBig="//imgwcs2.soufunimg.com/viewimage/huxing/2024_09/12/demo/748x600.png?t=1" data-imgSource="http://imgwcs2.soufunimg.com/huxing/2024_09/12/demo.png">
        <a href="javascript:void(0);"><img src="//imgwcs2.soufunimg.com/viewimage/huxing/2024_09/12/demo/124x82.png?t=1" /><p>测评图</p></a>
      </li>
      <li class="no_video" data-hximgurl="//imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/124x82.png?t=1" data-id="1" data-imgBig="//imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/748x600.png?t=1" data-imgSource="http://imgwcs2.soufunimg.com/house/2024_09/12/demo-layout.png">
        <a href="javascript:void(0);"><img src="//imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/124x82.png?t=1" /><p>小高89平米A户型</p></a>
      </li>
    </ul>
    <script>
      pageConfig.publicConfig = { city: '天津', newcode: '1110130049', urlPath:'//tj.newhouse.fang.com/loupan/1110130049' };
      pageConfig.photodetailurl = "//tj.newhouse.fang.com/loupan/1110130049/house/ajax/getphotodetail/";
      pageConfig.hxid = "132247";
      pageConfig.csrf = "token-123";
    </script>
  </body>
</html>
"""


MOBILE_HOUSEPRICE_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>津铁格调罗宁花园一房一价-天津房天下</title>
  </head>
  <body>
    <section class="fj-top-box">
      <div class="fj-banner">
        <h1>津铁格调罗宁花园一房一价</h1>
        <p class="int"><span><em>10#</em></span><span>楼栋均价：<em>29534</em>元/㎡</span></p>
        <p class="time">数据更新时间：2026.04.07</p>
      </div>
      <div class="fj-top-nav">
        <ul class="scroll-nav c">
          <li dongid="101980">2#</li>
          <li dongid="172054" class="active">10#</li>
          <li dongid="172053">12#</li>
        </ul>
      </div>
      <div class="fj-top-tags">
        <div class="tags">
          <div><i style="background:#FFCC99"></i>受理</div>
          <div><i style="background:#FF0000"></i>已售</div>
          <div><i style="background:#33CC00"></i>未售</div>
        </div>
      </div>
    </section>
    <section class="fj-lp-box no-scroll">
      <div class="fj-lp">
        <div class="tit-l">
          <div class="tit-t"><span>单元</span><span>楼层</span></div>
          <div><em>18</em>层</div>
          <div><em>17</em>层</div>
        </div>
        <div class="con">
          <ul class="fj-lp-top">
            <li><div class="tit-t"><em>1</em>单元</div></li>
            <li><div class="tit-t"><em>2</em>单元</div></li>
          </ul>
          <ul>
            <li>
              <div class="c">
                <div>
                  <a
                    class="btndong"
                    data-href="https://m.fang.com/xf/tj/1110130049_531.htm"
                    data-price="31947.4"
                    data-totalprice="0"
                    data-hxid="132247"
                    data-jianzhumianji="89.39"
                    data-color="#33CC00"
                    style="color:#33CC00"
                  >
                    <div class="num"><span>1801</span></div>
                    <div class="con-int">
                      <p>89.39㎡</p>
                      <div class="price"><em>31947.4</em>元/㎡</div>
                    </div>
                  </a>
                </div>
                <div>
                  <a
                    class="btndong"
                    data-href="https://m.fang.com/xf/tj/1110130049_532.htm"
                    data-price="32000"
                    data-totalprice="0"
                    data-hxid="132249"
                    data-jianzhumianji="102.69"
                    data-color="#FF0000"
                    style="color:#FF0000"
                  >
                    <div class="num"><span>1802</span></div>
                    <div class="con-int">
                      <p>102.69㎡</p>
                      <div class="price"><em>32000</em>元/㎡</div>
                    </div>
                  </a>
                </div>
              </div>
            </li>
            <li>
              <div class="c">
                <div>
                  <a
                    class="btndong"
                    data-href="https://m.fang.com/xf/tj/1110130049_529.htm"
                    data-price="29789.5"
                    data-totalprice="0"
                    data-hxid="132247"
                    data-jianzhumianji="89.39"
                    data-color="#33CC00"
                    style="color:#33CC00"
                  >
                    <div class="num"><span>1701</span></div>
                    <div class="con-int">
                      <p>89.39㎡</p>
                      <div class="price"><em>29789.5</em>元/㎡</div>
                    </div>
                  </a>
                </div>
                <div>
                  <a
                    class="btndong"
                    data-href="https://m.fang.com/xf/tj/1110130049_530.htm"
                    data-price="29842.1"
                    data-totalprice="0"
                    data-hxid="132249"
                    data-jianzhumianji="102.69"
                    data-color="#FFCC99"
                    style="color:#FFCC99"
                  >
                    <div class="num"><span>1702</span></div>
                    <div class="con-int">
                      <p>102.69㎡</p>
                      <div class="price"><em>29842.1</em>元/㎡</div>
                    </div>
                  </a>
                </div>
              </div>
            </li>
          </ul>
        </div>
      </div>
    </section>
    <div class="fj-more-lp"><span>本楼盘共482套房源</span></div>
    <script>
      pageConfig.newcode = "1110130049";
      pageConfig.projname = "津铁格调罗宁花园";
      pageConfig.dongid = "172054";
    </script>
  </body>
</html>
"""


MOBILE_FLOORPLAN_DETAIL_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>津铁格调罗宁花园89㎡户型图-天津房天下</title>
  </head>
  <body>
    <section class="xqCard xqItems">
      <div class="xq-bigtit">
        <div class="t"><h1>3室2厅2卫1厨</h1><span class="tag">在售</span></div>
      </div>
      <div class="xq-hx-int">小高89平米A户型 | 建面：89㎡ | 朝向：南</div>
      <ul class="xq-hx-int2">
        <li><span>所属楼栋</span><div class="ld"><p><i>1栋</i><i>2栋</i><i>10栋</i></p></div></li>
        <li><span>所属楼盘</span><div><a href="https://m.fang.com/xf/tj/1110130049.htm">津铁格调罗宁花园</a></div></li>
      </ul>
      <div class="price-box"><span class="price">约250-270万元/套</span></div>
    </section>
    <div class="xqfocusbox hx-card">
      <div class="swiper-container focusImage">
        <ul class="swiper-wrapper">
          <li class="swiper-slide" data-type="测评图">
            <a><img data-showbigimg="spaceComplexPicUrl" data-src="http://img.example.test/top-review.png" src="//img.example.test/top-review-thumb.png" /></a>
          </li>
          <li class="swiper-slide" data-type="户型图">
            <a><img data-showbigimg="hx" src="//img.example.test/top-layout-large.png" /></a>
          </li>
        </ul>
      </div>
    </div>
    <section class="xqItems">
      <div class="hx-numbox">
        <ul class="score-list">
          <li class="red"><span>基础测评</span><div></div><span>9</span></li>
          <li class="red"><span>空间测评</span><div></div><span>8.5</span></li>
          <li class="red"><span>采光通风</span><div></div><span>9.6</span></li>
        </ul>
      </div>
    </section>
    <div class="xq-hx-pingce">
      <section class="xqItems">
        <h3 class="hx-pf-tit"><i class="icon icon1"></i><span>户型信息</span></h3>
        <div class="hx-int-list">
          <ul><li>1个阳台</li><li>南北通透</li></ul>
        </div>
      </section>
      <section class="xqItems">
        <h3 class="hx-pf-tit"><i class="icon icon2"></i><span>空间测评</span><span class="numbox">良好<em>8.5</em></span></h3>
        <div class="hx-pf-int">
          <div class="imgbox"><img data-showbigimg="spaceRulerComplexPicUrl" data-src="http://img.example.test/space-ruler.png" src="//img.example.test/space-ruler-thumb.png" /></div>
          <div class="hx-pf-table">
            <table>
              <tr><th></th><th>面积(㎡)</th><th>面宽(m)</th><th>进深(m)</th><th>评价</th></tr>
              <tr><td><span class="t">主卧</span></td><td>9.9</td><td>3</td><td>4.1</td><td><span class="icon lv3">良好</span></td></tr>
              <tr><td><span class="t">餐厅</span></td><td>4.6</td><td>3.6</td><td>1.3</td><td><span class="icon lv3">良好</span></td></tr>
            </table>
          </div>
        </div>
      </section>
      <section class="xqItems">
        <h3 class="hx-pf-tit"><i class="icon icon4"></i><span>通风测评</span><span class="numbox">极佳<em>9.6</em></span></h3>
        <div class="hx-pf-int">
          <div class="imgbox"><img data-showbigimg="windComplexPicUrl" data-src="http://img.example.test/wind.png" src="//img.example.test/wind-thumb.png" /></div>
        </div>
      </section>
      <section class="xqItems">
        <h3 class="hx-pf-tit"><i class="icon icon3"></i><span>采光测评</span><span class="numbox">极佳<em>9.6</em></span></h3>
        <div class="hx-pf-int">
          <div class="hx-pf-table">
            <table>
              <tr><th></th><th>采光性</th><th>评价</th></tr>
              <tr><td><span class="t">起居室</span></td><td><div class="hx-data-bar"><span style="width:100%"></span><i>248%</i></div></td><td><span class="icon lv1">极佳</span></td></tr>
            </table>
          </div>
        </div>
      </section>
      <section class="xqItems">
        <h3 class="hx-pf-tit"><i class="icon icon5"></i><span>房屋细节</span></h3>
        <div class="hx-pf-int">
          <h4><em>起居室</em> 15.8㎡ | 面宽6.3m | 进深3.6m</h4>
          <ul class="hx-xj-list">
            <li><span>优秀</span>起居室南向采光通风都很好。</li>
            <li><span>连接阳台</span>适合家庭聚会。</li>
          </ul>
          <h4><em>主卧</em> 9.9㎡ | 面宽3m | 进深4.1m</h4>
          <ul class="hx-xj-list">
            <li><span>主卧带卫生间</span>私密性较强。</li>
          </ul>
        </div>
      </section>
    </div>
    <div class="photoBox out-photo" style="display:none;">
      <div class="swiper-container photo-swiper bigImageSwiper" style="display:none;">
        <div class="swiper-wrapper">
          <div class="swiper-slide photoBoxSwiper"><div class="img ComplexEvaluationPic swiper-zoom-container"><img src="http://img.example.test/top-review-big.png" width="100%"></div></div>
          <div class="swiper-slide photoBoxSwiper"><div class="img hx swiper-zoom-container"><img src="http://img.example.test/top-layout-big.png" width="100%"></div></div>
        </div>
      </div>
    </div>
    <script>
      pageConfig.newcode = "1110130049";
      pageConfig.hxid = "132247";
    </script>
  </body>
</html>
"""


DELIVERY_DETAIL_HTML = """
<!DOCTYPE html>
<html>
  <head>
    <title>津铁格调罗宁花园项目预售_开盘_优惠_交房信息 - 天津房天下</title>
  </head>
  <body>
    <script>
      pageConfig.publicConfig = { city: '天津', newcode: '1110130049', urlPath:'//tj.newhouse.fang.com/loupan/1110130049' };
    </script>
    <ul class="storyUL">
      <li class="storyList">
        <div class="sLTime">2027-06-30<div class="sLDot"></div></div>
        <p class="c6_f14 bold">交房时间：预计2027年6月交房</p>
        <p class="c6_f14">交房楼栋：1#,2#,3#,4#,5#,6#,7#,8#,9#</p>
        <p class="c6_f14">交房详情：预计2027年6月交房</p>
      </li>
    </ul>
  </body>
</html>
"""


def test_parse_fang_detail_html_extracts_core_fields_and_layouts() -> None:
    parsed = parse_fang_detail_html(
        DETAIL_HTML,
        detail_url="https://tj.newhouse.fang.com/loupan/1110130011.htm",
    )

    assert parsed["newcode"] == "1110130011"
    assert parsed["developer"] == "天津泰达建设集团有限公司"
    assert parsed["sale_status"] == "在售"
    assert parsed["district"] == "南开"
    assert parsed["build_category"] == "板楼"
    assert parsed["decoration_status"] == "带装修"
    assert parsed["finish_date"] == "2027-03-31"
    assert parsed["finish_date_text"] == "预计2027年3月交房"
    assert parsed["finish_detail_url"] == "https://tj.newhouse.fang.com/loupan/1110130011/dongtai/5_1/"
    assert len(parsed["layouts"]) == 2
    assert parsed["layouts"][0]["layout_name"] == "格调观麟花园Ⅱ期高层100平米A1户型"
    assert parsed["layouts"][0]["layout_area_sqm"] == 100.0
    assert parsed["layouts"][1]["thumbnail_url"] == (
        "https://loupanw.soufunimg.com/viewimage/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13/262x262.jpg?t=1"
    )


def test_parse_fang_floorplan_detail_html_extracts_price_and_building_distribution() -> None:
    parsed = parse_fang_floorplan_detail_html(
        FLOORPLAN_DETAIL_HTML,
        detail_url="https://tj.newhouse.fang.com/loupan/1110130049/photo/d_house_132247.htm",
    )

    assert parsed["newcode"] == "1110130049"
    assert parsed["hxid"] == "132247"
    assert parsed["project_name"] == "津铁格调罗宁花园"
    assert parsed["layout_name"] == "小高89平米A户型"
    assert parsed["room_text"] == "3室2厅2卫1厨"
    assert parsed["building_area_sqm"] == 89.0
    assert parsed["sale_status"] == "在售"
    assert parsed["building_distribution_text"] == "1#、2#、15#、14#"
    assert parsed["building_distribution"] == ["1#", "2#", "15#", "14#"]
    assert parsed["price_total_text"] == "250-270 万元/套"
    assert parsed["layout_tags"] == ["南北通透", "全明格局"]
    assert parsed["image_url"] == (
        "https://imgwcs2.soufunimg.com/viewimage/huxing/2024_09/12/demo/748x600.png?t=1"
    )
    assert parsed["source_image_url"] == "http://imgwcs2.soufunimg.com/huxing/2024_09/12/demo.png"
    assert len(parsed["image_items"]) == 2
    assert parsed["image_items"][0]["kind"] == "review"
    assert parsed["image_items"][0]["source_image_url"] == "http://imgwcs2.soufunimg.com/huxing/2024_09/12/demo.png"
    assert parsed["image_items"][1]["kind"] == "layout"
    assert parsed["image_items"][1]["source_image_url"] == "http://imgwcs2.soufunimg.com/house/2024_09/12/demo-layout.png"
    assert parsed["photodetail_ajax_url"] == (
        "https://tj.newhouse.fang.com/loupan/1110130049/house/ajax/getphotodetail/"
    )
    assert parsed["csrf_token"] == "token-123"


def test_parse_fang_mobile_building_sales_html_extracts_room_snapshots() -> None:
    parsed = parse_fang_mobile_building_sales_html(
        MOBILE_HOUSEPRICE_HTML,
        page_url="https://m.fang.com/xf/business/houseprice/tj/1110130049/172054/",
    )

    assert parsed["newcode"] == "1110130049"
    assert parsed["project_name"] == "津铁格调罗宁花园"
    assert parsed["building_name"] == "10#"
    assert parsed["dongid"] == "172054"
    assert parsed["average_price_text"] == "29534 元/㎡"
    assert parsed["capture_date"] == "2026-04-07"
    assert parsed["project_total_rooms"] == 482
    assert len(parsed["building_switches"]) == 3
    assert parsed["building_switches"][1]["is_current"] is True
    assert parsed["status_legend"][0]["status_code"] == "pending"
    assert parsed["status_legend"][1]["status_code"] == "sold"
    assert parsed["status_legend"][2]["status_code"] == "unsold"
    assert parsed["unit_labels"] == ["1 单元", "2 单元"]
    assert parsed["floor_labels"] == ["18 层", "17 层"]
    assert parsed["room_count"] == 4
    assert parsed["room_cells"][0]["room_label"] == "10#-1 单元-18-1801"
    assert parsed["room_cells"][0]["status_code"] == "unsold"
    assert parsed["room_cells"][1]["status_code"] == "sold"
    assert parsed["room_cells"][2]["status_code"] == "unsold"
    assert parsed["room_cells"][3]["status_code"] == "pending"
    assert parsed["room_cells"][0]["source_hxid"] == "132247"
    assert parsed["room_cells"][0]["unit_price_yuan_per_sqm"] == 31947.4
    assert parsed["room_cells"][0]["room_detail_url"] == "https://m.fang.com/xf/tj/1110130049_531.htm"


def test_parse_fang_mobile_building_sales_html_handles_single_list_multi_floor_layout() -> None:
    html = """
    <!DOCTYPE html>
    <html>
      <head>
        <title>津铁格调罗宁花园一房一价-天津房天下</title>
      </head>
      <body>
        <section class="fj-top-box">
          <div class="fj-banner">
            <h1>津铁格调罗宁花园一房一价</h1>
            <p class="int"><span><em>11#</em></span><span>楼栋均价：<em>40133</em>元/㎡</span></p>
            <p class="time">数据更新时间：2026.04.07</p>
          </div>
          <div class="fj-top-tags">
            <div class="tags">
              <div><i style="background:#FFCC99"></i>受理</div>
              <div><i style="background:#FF0000"></i>已售</div>
              <div><i style="background:#33CC00"></i>未售</div>
            </div>
          </div>
        </section>
        <section class="fj-lp-box">
          <div class="fj-lp">
            <div class="tit-l">
              <div><em>10</em>层</div>
              <div><em>9</em>层</div>
            </div>
            <div class="con">
              <ul>
                <li>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_333.htm" data-price="37150" data-totalprice="0" data-hxid="132246" data-jianzhumianji="107.70" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1001</span></div>
                        <div class="con-int"><p>107.7㎡</p><div class="price"><em>37150</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_334.htm" data-price="38030" data-totalprice="0" data-hxid="132246" data-jianzhumianji="107.70" data-color="#33CC00" style="color:#33CC00">
                        <div class="num"><span>1002</span></div>
                        <div class="con-int"><p>107.7㎡</p><div class="price"><em>38030</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_349.htm" data-price="37150" data-totalprice="0" data-hxid="132246" data-jianzhumianji="107.70" data-color="#FFCC99" style="color:#FFCC99">
                        <div class="num"><span>901</span></div>
                        <div class="con-int"><p>107.7㎡</p><div class="price"><em>37150</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_350.htm" data-price="38030" data-totalprice="0" data-hxid="132246" data-jianzhumianji="107.70" data-color="#33CC00" style="color:#33CC00">
                        <div class="num"><span>902</span></div>
                        <div class="con-int"><p>107.7㎡</p><div class="price"><em>38030</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                </li>
              </ul>
            </div>
          </div>
        </section>
        <script>
          pageConfig.newcode='1110130049';
          pageConfig.projname='津铁格调罗宁花园';
          pageConfig.dongid='167652';
        </script>
      </body>
    </html>
    """

    parsed = parse_fang_mobile_building_sales_html(
        html,
        page_url="https://m.fang.com/xf/business/houseprice/tj/1110130049/167652/",
    )

    assert parsed["building_name"] == "11#"
    assert parsed["dongid"] == "167652"
    assert parsed["unit_labels"] == ["1 单元", "2 单元"]
    assert parsed["floor_labels"] == ["10 层", "9 层"]
    assert parsed["room_count"] == 4
    assert parsed["room_cells"][0]["room_label"] == "11#-1 单元-10-1001"
    assert parsed["room_cells"][0]["status_code"] == "sold"
    assert parsed["room_cells"][1]["status_code"] == "unsold"
    assert parsed["room_cells"][2]["status_code"] == "pending"
    assert parsed["room_cells"][3]["room_no"] == "902"


def test_parse_fang_mobile_building_sales_html_handles_grouped_unit_columns() -> None:
    html = """
    <!DOCTYPE html>
    <html>
      <head>
        <title>津铁格调罗宁花园一房一价-天津房天下</title>
      </head>
      <body>
        <section class="fj-top-box">
          <div class="fj-banner">
            <h1>津铁格调罗宁花园一房一价</h1>
            <p class="int"><span><em>2#</em></span><span>楼栋均价：<em>29534</em>元/㎡</span></p>
            <p class="time">数据更新时间：2026.04.07</p>
          </div>
          <div class="fj-top-tags">
            <div class="tags">
              <div><i style="background:#FFCC99"></i>受理</div>
              <div><i style="background:#FF0000"></i>已售</div>
              <div><i style="background:#33CC00"></i>未售</div>
            </div>
          </div>
        </section>
        <section class="fj-lp-box">
          <div class="fj-lp">
            <div class="tit-l">
              <div><em>18</em>层</div>
              <div><em>17</em>层</div>
            </div>
            <div class="con">
              <ul class="fj-lp-top">
                <li><div class="tit-t">1 单元</div></li>
                <li><div class="tit-t">2 单元</div></li>
              </ul>
              <ul>
                <li>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_117.htm" data-price="32000" data-totalprice="0" data-hxid="132247" data-jianzhumianji="89.01" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1801</span></div>
                        <div class="con-int"><p>89.01㎡</p><div class="price"><em>32000</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_118.htm" data-price="32100" data-totalprice="0" data-hxid="132249" data-jianzhumianji="102.25" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1802</span></div>
                        <div class="con-int"><p>102.25㎡</p><div class="price"><em>32100</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_115.htm" data-price="31900" data-totalprice="0" data-hxid="132247" data-jianzhumianji="89.01" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1701</span></div>
                        <div class="con-int"><p>89.01㎡</p><div class="price"><em>31900</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_116.htm" data-price="32000" data-totalprice="0" data-hxid="132249" data-jianzhumianji="102.25" data-color="#33CC00" style="color:#33CC00">
                        <div class="num"><span>1702</span></div>
                        <div class="con-int"><p>102.25㎡</p><div class="price"><em>32000</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                </li>
                <li>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_153.htm" data-price="32000" data-totalprice="0" data-hxid="132249" data-jianzhumianji="102.25" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1801</span></div>
                        <div class="con-int"><p>102.25㎡</p><div class="price"><em>32000</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_154.htm" data-price="32100" data-totalprice="0" data-hxid="132247" data-jianzhumianji="89.01" data-color="#33CC00" style="color:#33CC00">
                        <div class="num"><span>1802</span></div>
                        <div class="con-int"><p>89.01㎡</p><div class="price"><em>32100</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                  <div class="c">
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_151.htm" data-price="31900" data-totalprice="0" data-hxid="132249" data-jianzhumianji="102.25" data-color="#FF0000" style="color:#FF0000">
                        <div class="num"><span>1701</span></div>
                        <div class="con-int"><p>102.25㎡</p><div class="price"><em>31900</em>元/㎡</div></div>
                      </a>
                    </div>
                    <div>
                      <a class="btndong" data-href="/xf/tj/1110130049_152.htm" data-price="32000" data-totalprice="0" data-hxid="132247" data-jianzhumianji="89.01" data-color="#33CC00" style="color:#33CC00">
                        <div class="num"><span>1702</span></div>
                        <div class="con-int"><p>89.01㎡</p><div class="price"><em>32000</em>元/㎡</div></div>
                      </a>
                    </div>
                  </div>
                </li>
              </ul>
            </div>
          </div>
        </section>
        <script>
          pageConfig.newcode='1110130049';
          pageConfig.projname='津铁格调罗宁花园';
          pageConfig.dongid='101980';
        </script>
      </body>
    </html>
    """

    parsed = parse_fang_mobile_building_sales_html(
        html,
        page_url="https://m.fang.com/xf/business/houseprice/tj/1110130049/101980/",
    )

    assert parsed["building_name"] == "2#"
    assert parsed["unit_labels"] == ["1 单元", "2 单元"]
    assert parsed["floor_labels"] == ["18 层", "17 层"]
    assert parsed["room_count"] == 8
    assert parsed["room_cells"][0]["unit_no"] == "1 单元"
    assert parsed["room_cells"][0]["floor_no"] == "18"
    assert parsed["room_cells"][0]["room_label"] == "2#-1 单元-18-1801"
    assert parsed["room_cells"][3]["status_code"] == "unsold"
    assert parsed["room_cells"][4]["unit_no"] == "2 单元"
    assert parsed["room_cells"][4]["floor_no"] == "18"
    assert parsed["room_cells"][5]["room_label"] == "2#-2 单元-18-1802"
    assert parsed["room_cells"][5]["status_code"] == "unsold"


def test_parse_fang_mobile_floorplan_detail_html_extracts_metrics_and_big_images() -> None:
    parsed = parse_fang_mobile_floorplan_detail_html(
        MOBILE_FLOORPLAN_DETAIL_HTML,
        detail_url="https://m.fang.com/xf/tj/1110130049/132247.htm",
    )

    assert parsed["newcode"] == "1110130049"
    assert parsed["hxid"] == "132247"
    assert parsed["project_name"] == "津铁格调罗宁花园"
    assert parsed["layout_name"] == "小高89平米A户型"
    assert parsed["room_text"] == "3室2厅2卫1厨"
    assert parsed["sale_status"] == "在售"
    assert parsed["layout_area_text"] == "89㎡"
    assert parsed["layout_area_sqm"] == 89.0
    assert parsed["orientation_text"] == "南"
    assert parsed["building_distribution"] == ["1栋", "2栋", "10栋"]
    assert parsed["price_reference_text"] == "约250-270万元/套"
    assert parsed["layout_tags"] == ["1个阳台", "南北通透"]

    image_kinds = [item["kind"] for item in parsed["image_items"]]
    assert image_kinds == ["review", "layout", "space_ruler", "wind"]
    assert parsed["image_items"][0]["source_image_url"] == "http://img.example.test/top-review.png"
    assert parsed["image_items"][1]["source_image_url"] == "http://img.example.test/top-layout-big.png"
    assert parsed["image_items"][2]["source_image_url"] == "http://img.example.test/space-ruler.png"
    assert parsed["image_items"][3]["source_image_url"] == "http://img.example.test/wind.png"

    metric_groups = [item["group_key"] for item in parsed["metrics"]]
    assert metric_groups[:3] == ["score", "score", "score"]
    assert "space" in metric_groups
    assert "lighting" in metric_groups
    assert "room_detail" in metric_groups
    space_metric = next(item for item in parsed["metrics"] if item["group_key"] == "space")
    lighting_metric = next(item for item in parsed["metrics"] if item["group_key"] == "lighting")
    room_detail_metric = next(item for item in parsed["metrics"] if item["group_key"] == "room_detail")
    assert space_metric["label"] == "主卧"
    assert space_metric["extra"]["width_m"] == 3.0
    assert lighting_metric["label"] == "起居室"
    assert lighting_metric["extra"]["light_percent"] == 248.0
    assert room_detail_metric["label"] == "起居室"
    assert room_detail_metric["extra"]["depth_m"] == 3.6


def test_parse_fang_delivery_detail_html_extracts_delivery_fields() -> None:
    parsed = parse_fang_delivery_detail_html(
        DELIVERY_DETAIL_HTML,
        detail_url="https://tj.newhouse.fang.com/loupan/1110130049/dongtai/5_1/",
    )

    assert parsed["newcode"] == "1110130049"
    assert parsed["timeline_date"] == "2027-06-30"
    assert parsed["finish_date"] == "2027-06-30"
    assert parsed["finish_date_text"] == "预计2027年6月交房"
    assert parsed["finish_buildings_text"] == "1#,2#,3#,4#,5#,6#,7#,8#,9#"
    assert parsed["finish_detail_text"] == "预计2027年6月交房"


def test_parse_fang_yfyj_html_extracts_area_and_price() -> None:
    rows = parse_fang_yfyj_html(
        YFYJ_HTML,
        base_url="https://tj.newhouse.fang.com/loupan/1110130011.htm",
    )

    assert len(rows) == 2
    assert rows[0]["title"] == "4#-1单元-25-2501"
    assert rows[0]["layout_structure"] == "3室2厅2卫"
    assert rows[0]["area_sqm"] == 121.54
    assert rows[0]["unit_price_yuan_per_sqm"] == 46097.0
    assert rows[1]["href"] == "https://tj.newhouse.fang.com/loupan/1110130011/fangyuan.htm?dongid=101825"


def test_derive_floorplan_candidate_urls_keeps_thumb_and_builds_large_variants() -> None:
    candidates = derive_floorplan_candidate_urls(
        "//loupanw.soufunimg.com/viewimage/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13/262x262.jpg?t=1"
    )

    assert candidates[0] == (
        "https://loupanw.soufunimg.com/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13.jpg"
    )
    assert (
        "https://loupanw.soufunimg.com/viewimage/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13/800x800.jpg"
    ) in candidates
    assert (
        "https://loupanw.soufunimg.com/viewimage/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13/1400x1050.jpg"
    ) in candidates
    assert (
        "https://loupanw.soufunimg.com/viewimage/housepic/20260226/"
        "8886050e-8565-4d67-9fd6-0c00afa00f13/262x262.jpg?t=1"
    ) in candidates


def test_derive_floorplan_candidate_urls_upgrades_124x82_detail_thumbs() -> None:
    candidates = derive_floorplan_candidate_urls(
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/124x82.png?t=1"
    )

    assert candidates[0] == "https://imgwcs2.soufunimg.com/house/2024_09/12/demo-layout.png"
    assert (
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/1400x1050.png"
    ) in candidates
    assert (
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/900x600.png"
    ) in candidates
    assert (
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/748x600.png"
    ) in candidates
    assert (
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_09/12/demo-layout/124x82.png?t=1"
    ) in candidates


def test_parse_fang_album_html_extracts_categories_and_images() -> None:
    parsed = parse_fang_album_html(
        ALBUM_HTML,
        page_url="https://tj.newhouse.fang.com/loupan/1110130049/photo/list_904.htm",
    )

    assert parsed["newcode"] == "1110130049"
    assert parsed["current_category_code"] == "904"
    assert parsed["current_category_name"] == "效果图"
    assert parsed["current_category_count"] == 2
    assert parsed["category_count"] == 3
    assert parsed["categories"][1]["category_name"] == "实景图"
    assert parsed["image_count"] == 2
    assert parsed["images"][0]["title"] == "鸟瞰图"
    assert parsed["images"][0]["detail_page_url"] == "https://tj.newhouse.fang.com/loupan/1110130049/photo/d_other_1.htm"
    assert parsed["images"][0]["image_url"] == "https://imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/1400x1050.jpg?t=1"
    assert parsed["images"][1]["thumb_strip_url"] == "https://imgwcs2.soufunimg.com/viewimage/house/2024_12/25/bbb/148x110.png?t=1"


def test_derive_fang_album_image_candidate_urls_includes_large_variants() -> None:
    candidates = derive_fang_album_image_candidate_urls(
        "https://imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/174x116.jpg?t=1"
    )

    assert candidates[0] == "https://imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/174x116.jpg?t=1"
    assert "https://imgwcs2.soufunimg.com/viewimage/house/2024_12/25/aaa/1400x1050.jpg?t=1" in candidates
    assert "https://imgwcs2.soufunimg.com/house/2024_12/25/aaa.jpg" in candidates


def test_parse_fang_album_html_extracts_panorama_thumbnails_when_no_list_items() -> None:
    parsed = parse_fang_album_html(
        PANORAMA_ALBUM_HTML,
        page_url="https://tj.newhouse.fang.com/loupan/1110131565/photo/list_999.htm",
    )

    assert parsed["current_category_code"] == "999"
    assert parsed["image_count"] == 2
    assert parsed["images"][0]["viewer_url"] == "https://vr.fang.com/design/vr/decoration/xf/100805/100806?city=天津&newcode=1110131565"
    assert parsed["images"][0]["image_url"] == (
        "https://vr360img.soufunimg.com/viewimage/aidesign/2026/02/08/vr/"
        "4249a7868072467c8f3bfda0e5a06aae/pano_f/148x110.jpg?t=1"
    )


def test_parse_fang_fangyuan_overview_html_extracts_buildings_and_legend() -> None:
    parsed = parse_fang_fangyuan_overview_html(FANGYUAN_OVERVIEW_HTML)

    assert parsed["current_building_title"] == "津铁格调罗宁花园5#"
    assert parsed["current_building_dongid"] == "101990"
    assert parsed["building_switch_count"] == 3
    assert parsed["building_switches"][2]["dongid"] == "167779"
    assert parsed["project_total_rooms"] == 386
    assert parsed["status_legend"] == [
        {"label": "受理", "color": "#FFCC99"},
        {"label": "已售", "color": "#FF0000"},
        {"label": "未售", "color": "#33CC00"},
    ]
    assert parsed["has_room_matrix_cells"] is False


def test_parse_fang_room_matrix_html_extracts_room_level_fields() -> None:
    parsed = parse_fang_room_matrix_html(
        ROOM_MATRIX_HTML,
        base_url="https://tj.newhouse.fang.com/loupan/1110130049/fangyuan.htm?dongid=167779",
    )

    assert parsed["current_building_title"] == "津铁格调罗宁花园15#"
    assert parsed["current_building_dongid"] == "167779"
    assert parsed["current_building_unit_count"] == 2
    assert parsed["current_building_household_count"] == 70
    assert parsed["current_building_floor_count"] == 18
    assert parsed["project_total_rooms"] == 386
    assert parsed["status_legend"][0] == {"label": "受理", "color": "#FFCC99"}
    assert parsed["floor_labels"] == ["18层", "17层"]
    assert parsed["unit_columns"] == ["1单元", "1单元", "2单元", "2单元"]
    assert parsed["room_count"] == 8
    assert parsed["status_counts"] == {"未售": 7, "已售": 1}

    first_room = parsed["room_cells"][0]
    assert first_room["floor_label"] == "18层"
    assert first_room["unit_name"] == "1单元"
    assert first_room["room_number"] == "1801"
    assert first_room["area_sqm"] == 89.65
    assert first_room["unit_price_yuan_per_sqm"] == 32110.0
    assert first_room["sale_status"] == "未售"
    assert first_room["status_color"] == "#33CC00"
    assert first_room["room_detail_url"] == "https://tj.newhouse.fang.com/loupan/1110130049/167779_368.htm"
