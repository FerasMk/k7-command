"""Step-by-step guide: connecting K7 COMMAND to OBS and Twitch."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTabWidget, QTextBrowser, QVBoxLayout

CSS = """<style>
body { font-family: 'Segoe UI', Tahoma; font-size: 11pt; color: #e8e8ee; line-height: 1.75; }
h2 { color: #c9b3ff; margin-bottom: 4px; }
h3 { color: #c9b3ff; margin-top: 16px; }
.step { background: #1b1b24; border-radius: 8px; padding: 8px 12px; margin: 6px 0; }
.n { color: #9147ff; font-weight: bold; font-size: 13pt; }
code { background: #26262f; color: #ffd27a; padding: 1px 5px; border-radius: 4px; }
.tip { color: #7ee2a8; } .warn { color: #ffd27a; }
a { color: #a9c7ff; }
</style>"""


def obs_html(name):
    return CSS + f"""<div dir="rtl">
<h2>🎬 ربط البرنامج مع OBS</h2>
<p>الربط يصير مرة وحدة بس، ويخليك تتحكم في المشاهد والمايك والتسجيل بصوتك.</p>

<div class="step"><span class="n">1.</span> افتح <b>OBS</b> (لازم نسخة 28 أو أحدث، وأغلب الناس عندهم أحدث).</div>
<div class="step"><span class="n">2.</span> من القائمة اللي فوق: <b>Tools</b> ← <b>WebSocket Server Settings</b>.</div>
<div class="step"><span class="n">3.</span> فعّل ✅ <b>Enable WebSocket server</b>. وخلّ ✅ <b>Enable Authentication</b> مفعّل عشان الأمان.</div>
<div class="step"><span class="n">4.</span> اضغط <b>Show Connect Info</b>، وبيطلع لك:
  <br>• <b>Server Port</b> (غالباً <code>4455</code>)
  <br>• <b>Server Password</b>: اضغط Copy جنبها.</div>
<div class="step"><span class="n">5.</span> اضغط <b>OK</b> في OBS عشان يحفظ.</div>
<div class="step"><span class="n">6.</span> في K7 COMMAND، روح صفحة <b>🔗 الحسابات</b>، وفي قسم OBS:
  <br>• <b>العنوان:</b> خلّه <code>localhost</code>
  <br>• <b>المنفذ:</b> نفس الرقم اللي في OBS
  <br>• <b>كلمة السر:</b> الصقها
  <br>• فعّل «اتصل تلقائياً لما يفتح البرنامج»، واضغط <b>🔌 اتصال</b>.</div>
<div class="step"><span class="n">7.</span> روح صفحة <b>🎬 OBS</b> واضغط <b>🔄 جيب المشاهد والسورسات</b>.
  جنب كل مشهد اكتب الكلمات اللي بتقولها، مثل جنب <code>BRB</code> تكتب <code>برب, استراحة</code>.
  واختر <b>سورس المايك</b> تحت، واضغط <b>💾 حفظ</b>.</div>
<div class="step"><span class="n">8.</span> جرّب: «{name}، حوّل على البرب»، «{name}، اكتم المايك»، «{name}، ابدأ التسجيل».</div>

<h3>⚠️ لو ما اتصل</h3>
<p class="warn">• <b>refused</b> أو <b>ما قدرت أتصل</b>: يعني OBS مقفل، أو WebSocket مو مفعّل (الخطوة 3).
<br>• <b>authentication</b> أو <b>password</b>: كلمة السر غلط، انسخها من جديد (الخطوة 4).
<br>• <b>OBS على جهاز ثاني:</b> اكتب IP الجهاز بدل localhost، تلقاه في Show Connect Info.</p>
</div>"""


def twitch_html(name, has_client_id):
    dev = "" if has_client_id else """
<h3>🛠️ أول مرة بس: Client ID</h3>
<p class="warn">خانة Client ID فاضية عندك، فلازم تسوي هذي الخطوة مرة وحدة:</p>
<div class="step"><span class="n">أ.</span> ادخل <a href="https://dev.twitch.tv/console/apps">dev.twitch.tv/console/apps</a> وسجّل دخول بحساب تويتش.</div>
<div class="step"><span class="n">ب.</span> اضغط <b>Register Your Application</b>:
  <br>• <b>Name:</b> أي اسم، مثل <code>K7 COMMAND يوزرك</code>
  <br>• <b>OAuth Redirect URLs:</b> <code>http://localhost</code>
  <br>• <b>Category:</b> Application Integration
  <br>• <b>Client Type:</b> اختر <b>Public</b> ⚠️ مهم</div>
<div class="step"><span class="n">ج.</span> اضغط <b>Create</b>، وبعدها <b>Manage</b>، وانسخ <b>Client ID</b> والصقه في البرنامج.</div>
"""
    return CSS + f"""<div dir="rtl">
<h2>🟣 ربط البرنامج مع تويتش</h2>
<p>بعد الربط تقدر تكتب في الشات، وتغيّر العنوان واللعبة، وتسوي كليب وتصويت، وأكثر، وكله بصوتك.
والدخول يصير من صفحة تويتش الرسمية، والبرنامج ما يشوف كلمة سرّك أبد.</p>
{dev}
<h3>🔗 تسجيل الدخول</h3>
<div class="step"><span class="n">1.</span> روح صفحة <b>🔗 الحسابات</b> واضغط <b>🟣 تسجيل الدخول بتويتش</b>.</div>
<div class="step"><span class="n">2.</span> تنفتح لك صفحة تويتش في المتصفح، والبرنامج <b>ينسخ لك الكود تلقائياً</b>. لو طلب كود الصقه (Ctrl+V).</div>
<div class="step"><span class="n">3.</span> اضغط <b>Authorize</b>، وارجع للبرنامج. بيكتب لك «متصل كـ …» 🎉</div>
<div class="step"><span class="n">4.</span> جرّب: «{name}، اكتب في الشات حياكم الله»، «{name}، غيّر العنوان إلى سوالف»، «{name}، سوّ كليب».</div>

<h3>📌 أشياء تعرفها</h3>
<p>• <b>التصويت والتوقّع والإعلانات</b> لأصحاب <b>الأفلييت والبارتنر</b> بس (هذا شرط من تويتش).
<br>• <b>الكليب والماركر</b> يشتغلون بس وأنت <b>لايف</b>.
<br>• رسائل الشات تطلع <b>باسمك أنت</b>.
<br>• <b>البان والتايم أوت والرِيد والإعلان</b> يسألونك «متأكد؟» قبل التنفيذ.
<br>• لو طلع «الصلاحيات ناقصة» أو «انتهت صلاحية الدخول»: سجّل خروج وادخل من جديد.</p>
<p class="tip">💡 الأسماء الإنجليزية صعبة على التعرّف على الصوت. أضف أسماء الناس اللي تستخدمها كثير في صفحة <b>📇 البرامج والأسماء</b>، مثل «عبودي ← abood_tv».</p>
</div>"""


class GuideDialog(QDialog):
    def __init__(self, win, start="obs"):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("📖 شرح ربط OBS وتويتش")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(720, 640)
        name = win.core.assistant_name
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        for key, title, html in (("obs", "🎬 OBS", obs_html(name)),
                                 ("twitch", "🟣 تويتش", twitch_html(name, bool(win.cfg.get("client_id"))))):
            tb = QTextBrowser()
            tb.setOpenExternalLinks(True)
            tb.setHtml(html)
            tabs.addTab(tb, title)
        tabs.setCurrentIndex(1 if start == "twitch" else 0)
        lay.addWidget(tabs, 1)
        row = QHBoxLayout()
        go = QPushButton("🔗 افتح صفحة الحسابات")
        go.setObjectName("primary")
        go.clicked.connect(self._go_accounts)
        close = QPushButton("تمام")
        close.clicked.connect(self.accept)
        row.addWidget(go)
        row.addStretch()
        row.addWidget(close)
        lay.addLayout(row)

    def _go_accounts(self):
        self.win.tabs.setCurrentIndex(1)
        self.accept()
