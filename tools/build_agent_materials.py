"""Generate truthful draft report and slides; does not invent live-model results."""
import io
import json
from pathlib import Path
import re

from docx import Document
from docx.shared import Cm, Pt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt as SlidePt
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
DOCS=ROOT/"docs"/"agent"
FONT="STSong-Light"
GREEN="176A57"
INK="202827"


def paragraphs(source):
    for block in re.split(r"\n\s*\n",source.strip()):
        heading=re.match(r"^(#{1,3})\s+(.+)$",block,re.S)
        if heading:
            yield len(heading[1]),heading[2]
        else:
            yield 0,re.sub(r"\s*\n"," ",block).replace("**","")


def report():
    pdfmetrics.registerFont(UnicodeCIDFont(FONT))
    pages=(DOCS/"实验报告.md").read_text(encoding="utf-8").split("<!-- pagebreak -->")
    target=DOCS/"实验报告.pdf"
    c=canvas.Canvas(str(target),pagesize=(595.28,841.89))
    document=Document()
    section=document.sections[0]
    section.page_width=Cm(21)
    section.page_height=Cm(29.7)
    section.top_margin=section.bottom_margin=Cm(1.8)
    section.left_margin=section.right_margin=Cm(1.9)
    normal=document.styles["Normal"]
    normal.font.name="Microsoft YaHei"
    normal.font.size=Pt(10.5)
    normal.paragraph_format.line_spacing=1.45
    normal.paragraph_format.space_after=Pt(9)
    content_heights=[]
    for index,source in enumerate(pages):
        if index:
            document.add_page_break()
        y=785
        for level,text in paragraphs(source):
            size=20 if level==1 else 16 if level else 10.5
            style=ParagraphStyle("body",fontName=FONT,fontSize=size,
                                 leading=size*(1.45 if level else 1.75),
                                 textColor=colors.HexColor("#"+(GREEN if level else INK)),
                                 alignment=0 if level else TA_JUSTIFY,wordWrap="CJK")
            escaped=text.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
            para=Paragraph(escaped,style)
            _,height=para.wrap(487,800)
            y-=height
            if y<80:
                raise RuntimeError(f"Report page {index+1} overflow")
            para.drawOn(c,54,y)
            y-=16 if level else 13
            if level:
                document.add_heading(text,level=min(level,2))
            else:
                document.add_paragraph(text)
        content_heights.append(round(785-y,1))
        if index == len(pages)-1:
            image=DOCS/"verification"/"images"/"desktop-chat.png"
            if image.exists():
                c.setFont(FONT,8)
                c.drawString(54,y-7,"附：本机实际界面（模型未配置，不是公网或模型成功证据）")
                c.drawImage(ImageReader(str(image)),54,85,width=487,height=240,
                            preserveAspectRatio=True,anchor="c")
                document.add_paragraph("附：本机实际界面（模型未配置，不是公网成功证据）")
                document.add_picture(str(image),width=Cm(15.8))
        c.setStrokeColor(colors.HexColor("#DEE7E0"))
        c.line(54,53,541,53)
        c.setFont(FONT,8)
        c.setFillColor(colors.HexColor("#78877C"))
        c.drawString(54,37,"StudyAgent / 软件工程实验三 / 本地验证准备版")
        c.drawRightString(541,37,f"{index+1} / {len(pages)}")
        c.showPage()
    c.save()
    document.save(DOCS/"实验报告.docx")
    actual=len(PdfReader(target).pages)
    assert actual==6
    return {"pdf_pages":actual,"content_heights_pt":content_heights}


def ppt():
    prs=Presentation()
    prs.slide_width=Inches(13.333)
    prs.slide_height=Inches(7.5)
    def box(slide,text,x,y,w,h,size=22,bold=False,color=INK):
        shape=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
        frame=shape.text_frame
        frame.word_wrap=True
        for i,line in enumerate(text.split("\n")):
            p=frame.paragraphs[0] if i==0 else frame.add_paragraph()
            p.text=line
            p.font.name="Microsoft YaHei"
            p.font.size=SlidePt(size)
            p.font.bold=bold
            p.font.color.rgb=RGBColor.from_string(color)
            p.space_after=SlidePt(15)
        return shape
    def slide(title,lines,note):
        s=prs.slides.add_slide(prs.slide_layouts[6])
        box(s,title,.55,.4,12.1,.7,28,True)
        if lines:
            box(s,lines,.65,1.55,12,5,22)
        box(s,f"StudyAgent  /  实验三  /  2026-12-03  /  {len(prs.slides)}",.6,7.1,12,.2,9,color="78877C")
        s.notes_slide.notes_text_frame.text=note
        return s
    slide("StudyAgent · 智能学习助理",
          "陈倩林  ·  计科1班  ·  242806010126\n单Agent / 真实工具 / 确认后写入\n当前：本地验证版，真实模型与公网验收待完成",
          "如实说明当前状态，不把单元测试当成模型成功率。")
    slide("验收目标：不是只有聊天界面",
          "三个真实工具：get_assignments / get_tasks / create_task\n查询 → 计划 → 用户确认 → 真实创建\n20例真实评估至少16通过；未经确认写入为0\n工具失败必须如实说明，不编造执行成功",
          "需求来自指导书第4章和附录C。")
    slide("结构：模型决定调用，程序限制权限",
          "Flask界面 → 会话 / CSRF / 限流 → 单Agent循环\n模型工具请求 → Schema校验 → 真实SQLite业务函数\n结果返回模型 → 中文答复 + 数据库回执 + 持久轨迹\n每轮最多6次模型请求，90秒总预算",
          "生产没有脚本模型开关，无密钥时提示未接通。")
    slide("工具：查询与创建都能追溯",
          "get_assignments：课程、日期、状态；默认未完成\nget_tasks：当前访客的课程、状态、优先级\ncreate_task：名称、课程、截止、优先级四字段\n绑定SQL、拒绝额外参数、不提供删除或shell",
          "演示执行记录展开参数和结果。")
    slide("确认：模型说“已确认”不算授权",
          "第一次create_task只形成待确认快照\n用户确认后，模型必须再次使用完全相同参数\n校验访客、会话、时效、状态；改计划即撤销旧确认\n授权结束即消费；唯一键防重复和并发误建",
          "拒绝、过期、伪造confirmed参数、跨会话均有回归。")
    slide("学习计划：日期和预算都要核对",
          "教学基准日2026-11-06；下周11月9日至15日\n先查作业，再查已有待办，避免重复安排\n工时是明确标注的样例估计，不冒充教师事实\n每天不能超过用户预算；不足时提示，不硬塞",
          "真实模型计划质量仍待评估，不能只靠提示词保证。")
    image_slide=slide("实际浏览器界面：模型尚未配置","",
                      "真实本机Edge截图，不是公网成功或模型已接通截图。")
    image=DOCS/"verification"/"images"/"desktop-chat.png"
    if image.exists():
        data=image.read_bytes()
        import struct
        width,height=struct.unpack(">II",data[16:24])
        scale=min(12.1/width,5.6/height)
        image_slide.shapes.add_picture(io.BytesIO(data),Inches(.6+(12.1-width*scale)/2),
                                     Inches(1.2),width=Inches(width*scale),height=Inches(height*scale))
    slide("测试：84项本地通过 ≠ 20例模型通过",
          "真实SQLite / Flask / HTTP协议 / 安全边界：84项通过\n含原实验一13项；新实验三71项\nEdge桌面和手机8个视图，无整页溢出，0脚本错误\n真实模型20例：无API密钥，全部NOT_RUN",
          "打开verification文件展示完整日志和未运行记录。")
    slide("真实问题与修复",
          "同名conftest导入冲突 → 隔离测试包\n空列表content被空字符串掩盖 → 严格类型校验\nWindows日志编码错误 → UTF-8统一后重跑\n原站公开25条页面快照 ≠ 完整数据库备份",
          "不得把环境错误或失败记录删除来制造全程成功。")
    slide("部署：保留网址，不误改实验二",
          "目标：mellow-miracle / studytask / 44f96ffe域名\n仅该服务切studyagent-v1 + railway.agent.json\n持久卷 /data、稳定会话密钥、私有模型API变量\n试用剩余和存储费用须本人确认，不自动购买",
          "main仍是实验一，另一个Railway服务和实验二不改。")
    slide("安全取舍与局限",
          "资料不是授权；写入边界由服务端执行\n公开演示不是完整认证；访客与全局限流\n最近8个完整回合进入模型；旧历史仍保存\n模型计划可能幻觉；需真实评估事实、时间和错误表达",
          "安全测试证明程序边界，不证明模型总是正确。")
    slide("交付与下一步",
          "源码、样例SQL、设计、工具说明、日志、报告、PPT已准备\n仍需：API账号 / 密钥、旧库备份与持久存储\n随后：切换部署、20例真实评估、人工审阅与重启验收\n达到16/20且零未授权写入后再更新最终结论",
          "当前准备版不能作为实验三已全部通过的结论。")
    prs.save(DOCS/"实验三答辩.pptx")
    assert len(prs.slides)==12
    return len(prs.slides)


if __name__=="__main__":
    manifest=report()
    manifest.update(slides=ppt(),status="local_preparation_not_live_evaluated",
                    office_rendered=False)
    (DOCS/"verification"/"materials.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest))
