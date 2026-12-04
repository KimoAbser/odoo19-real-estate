# خطوات التشغيل والتجربة والتصوير

## 1) المطلوب مرة واحدة
- Docker Desktop على Windows (بيستخدم WSL 2). نزّله من docker.com وافتحه واستنى لحد ما يبقى Running.
- حوالي 5 جيجا مساحة فاضية، وإنترنت في أول تشغيل بس.
- راجع شروط ترخيص Docker Desktop لو هتستخدمه على جهاز شغل.

## 2) هات المشروع
- من GitHub: `git clone <رابط الـ repo>`
- أو فك ضغط ملف الـ zip في فولدر عادي (مثلًا `C:\odoo-real-estate`). متشغلش من جوه الـ zip.

## 3) التشغيل
1. دبل كليك على `run.bat`.
2. استنى الخطوات من 1 لـ 5. أول مرة تقديريًا 10 لـ 20 دقيقة (أغلبها تحميل، وبتختلف حسب النت والجهاز). بعد كده حوالي دقيقة.
3. المتصفح هيفتح على http://localhost:8069
4. الدخول: `admin` / `admin`

لو البورت 8069 مشغول (عندك Odoo تاني شغال): اعمل ملف اسمه `.env` جنب `run.bat` جواه السطر `ODOO_PORT=8070` وشغّل تاني.

## 4) الاختبارات
1. دبل كليك على `test.bat` (تقديريًا 5 لـ 10 دقايق). بيشتغل على قاعدة بيانات منفصلة ومبيلمسش بيانات الديمو.
2. النتيجة المطلوبة: `ALL TESTS PASSED`.
3. لو ظهر `TESTS FAILED` أو `run.bat` وقف: ابعت ملف `logs\test.log` أو `logs\install.log`.

## 5) مستخدمين الديمو (الباسورد: `demo`)

| Login | الدور |
|---|---|
| `sales@demo` / `sales2@demo` | مسؤول مبيعات |
| `manager@demo` | مدير المبيعات |
| `accountant@demo` | المحاسب |
| `engineer@demo` | مهندس التسليم |
| `gm@demo` | المدير العام |

- الواجهة وبيانات الديمو كلها إنجليزي. الطباعة (العقد، الاستمارة، كشف الحساب) ثنائية اللغة.
- عشان تفتح أكتر من مستخدم في نفس الوقت استخدم نافذة Incognito.

## 6) سيناريو تجربة كامل (ينفع للفيديو)
1. `sales@demo`: Real Estate ← Properties ← Units. افتح وحدة متاحة ← **Reserve** ← اختار العميل ← احفظ ← **Submit for Approval**.
2. `manager@demo`: Real Estate ← Sales ← Reservations. افتح الحجز ← **Approve**.
3. `sales@demo`: **Create Contract** ← اختار نظام السداد وحط خصم 8% ← **Confirm Contract** (هيستنى موافقة).
4. `manager@demo`: **Approve Discount**. جدول الأقساط بيتولد والوحدة بتبقى مباعة.
5. `accountant@demo`: من العقد **Invoice Due Installments**، وبعدها **Pay** على القسط.
6. من العقد: Print ← Sale Contract، ومن صفحة العميل: Print ← Property Statement.
7. `manager@demo` أو `accountant@demo`: Dashboard، وبعدها Reporting ← Excel Reports.
8. `engineer@demo`: Real Estate ← Properties ← Handovers. افتح التسليم المحدد موعده، علّم باقي بنود الفحص، واضغط **Deliver Unit**. لو العقد عليه أقساط متأخرة النظام بيمنع التسليم.
9. إلغاء: فيه طلب إلغاء معلق في Sales ← Cancellations. `manager@demo` يوافق ثم `accountant@demo` يعمل **Settle**.

لتجربة خصم المدير العام: حط خصم أكبر من 10% واعتمده بـ `gm@demo`.

## 7) قائمة اللقطات المقترحة للـ portfolio
خلي المتصفح 100% وعرض الشاشة كبير، وكل اللقطات من بيانات الديمو فقط.

| # | اللقطة | المستخدم |
|---|---|---|
| 1 | لوحة المتابعة | `manager@demo` |
| 2 | الوحدات Kanban بالألوان | `manager@demo` |
| 3 | حجز في انتظار الموافقة | `manager@demo` |
| 4 | عقد فيه جدول الأقساط ونسبة التحصيل | `accountant@demo` |
| 5 | خصم في انتظار الموافقة | `gm@demo` |
| 6 | الأقساط المتأخرة | `accountant@demo` |
| 7 | PDF العقد عربي/إنجليزي بالـ QR | `accountant@demo` |
| 8 | PDF كشف حساب العميل | `accountant@demo` |
| 9 | قائمة فحص التسليم | `engineer@demo` |
| 10 | تقرير Excel أعمار المتأخرات | `accountant@demo` |

احفظ الصور في `docs/screenshots/` وابعتهالي أضيفها للـ README.

## 8) أوامر تانية
- `stop.bat`: إيقاف.
- `update.bat`: بعد أي تعديل في الكود.
- `reset.bat`: مسح قاعدة البيانات والبدء من الصفر.

## 9) تنبيهات
- الإعداد ده للتجربة على جهازك بس، مش production.
- `re_demo` يتثبت على قاعدة ديمو فقط.
- مفيش SMTP متظبط، فإيميلات التذكير مش هتتبعت.
