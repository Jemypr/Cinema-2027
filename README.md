# Cinema-2027

## حالة الفرص والتحقق منها

تستخدم السجلات الحالات `open` و`upcoming` و`closed` و`not_announced` و
`under_review`. لا تُستنتج حالة الإغلاق من مرور التاريخ وحده. الحقل `opens`
لموعد بدء التقديم، و`deadline` لموعد الإغلاق؛ أما `deadlineType` فيوضح إن كان
الموعد ثابتاً أو متكرراً أو متعدد المراحل أو غير معلن/غير معروف. لا يعرض الموقع
تاريخاً غير متحقق كموعد حالي. ويظل السجل المغلق محفوظاً للتاريخ، مع شارة
«مغلق بالفعل».

تصف `lastVerified` و`verificationSource` و`verificationNotes` أدلة التحقق.
القيم الفارغة تعني أن التحقق لم يكتمل، ولا يجوز اعتبار الرابط أو نتيجة Gemini
إثباتاً. راجع [`DATA_AUDIT.md`](DATA_AUDIT.md) لحالة التدقيق الحالي.

## الاكتشاف والمراجعة البشرية

يعمل محرك الاكتشاف والتحقق بصورة مستقلة عن الموقع. الاكتشاف لا يعني التحقق؛
النتائج الخام لا تنشر ولا تصبح مؤكدة تلقائياً. راجع
[`README_DISCOVERY.md`](README_DISCOVERY.md) للتشغيل وإضافة المصادر وحدود
التحقق، و[`VERIFYING_OPPORTUNITIES.md`](VERIFYING_OPPORTUNITIES.md) لهرمية
المصادر وقائمة المراجعة البشرية. أداة التحديث الأسبوعي الآلية تستخدم النقل
المحمي في `safe_http.py`، وتضع المقترحات الجديدة ومواعيد Gemini تحت المراجعة.

## الاختبارات محلياً

يتطلب المشروع Python 3.12 لتطابق CI، والاختبارات لا تحتاج اتصالاً بالشبكة:

```sh
python3.12 -m py_compile safe_http.py discover.py verify.py update.py data_integrity.py tests/*.py
python3.12 -m unittest discover -s tests -v
ruby -e 'require "yaml"; YAML.load_file(".github/workflows/tests.yml")'
git diff --check
```
