package com.example.util

import com.example.model.Language

object AppStrings {

  fun getAppName(lang: Language): String = when (lang) {
    Language.ENGLISH -> "RawihGrading"
    Language.ARABIC -> "تقييم الرواة"
    Language.ROMAN_URDU -> "RawihGrading"
  }

  fun getAppSubtitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Hadith Narrator Research & Jarh wa Ta'dil Platform"
    Language.ARABIC -> "منصة أبحاث رواة الحديث وعلم الجرح والتعديل"
    Language.ROMAN_URDU -> "Uloom-ul-Hadith, Asma-ur-Rijal aur Jarh wa Ta'deel Platform"
  }

  // Navigation Tabs
  fun navHome(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Home"
    Language.ARABIC -> "الرئيسية"
    Language.ROMAN_URDU -> "Home"
  }

  fun navSearch(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Search"
    Language.ARABIC -> "البحث"
    Language.ROMAN_URDU -> "Talash"
  }

  fun navAiChat(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Gemini"
    Language.ARABIC -> "مساعد الذكاء"
    Language.ROMAN_URDU -> "Gemini AI"
  }

  fun navLibrary(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Library"
    Language.ARABIC -> "المكتبة"
    Language.ROMAN_URDU -> "Kutub Khana"
  }

  fun navBookmarks(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Bookmarks"
    Language.ARABIC -> "المحفوظات"
    Language.ROMAN_URDU -> "Mehfoozat"
  }

  fun navHistory(lang: Language): String = when (lang) {
    Language.ENGLISH -> "History"
    Language.ARABIC -> "السجل"
    Language.ROMAN_URDU -> "Tareekh"
  }

  fun navSettings(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Settings"
    Language.ARABIC -> "الإعدادات"
    Language.ROMAN_URDU -> "Settings"
  }

  fun navProfile(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Profile"
    Language.ARABIC -> "الملف"
    Language.ROMAN_URDU -> "Profile"
  }

  fun navMethodology(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Methodology"
    Language.ARABIC -> "القواعد والمنهج"
    Language.ROMAN_URDU -> "Qawaid-e-Jarh"
  }

  // Home Screen
  fun recentSearches(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Recent Searches"
    Language.ARABIC -> "عمليات البحث الأخيرة"
    Language.ROMAN_URDU -> "Haaliyah Talash"
  }

  fun recentlyResearched(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Recently Researched Narrators"
    Language.ARABIC -> "الرواة المدروسون حديثاً"
    Language.ROMAN_URDU -> "Haal me Tehqeeq shuda Ruwaat"
  }

  fun libraryStatistics(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Library Statistics"
    Language.ARABIC -> "إحصائيات المكتبة المعتمدة"
    Language.ROMAN_URDU -> "Kutub Khana ke Shumariat"
  }

  fun searchPlaceholder(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Search narrator name, kunya, or grade..."
    Language.ARABIC -> "ابحث عن اسم الراوي، الكنية، أو الرتبة..."
    Language.ROMAN_URDU -> "Rawi ka naam, kunyat, ya darja talash karein..."
  }

  fun allGenerations(lang: Language): String = when (lang) {
    Language.ENGLISH -> "All Eras"
    Language.ARABIC -> "جميع الطبقات"
    Language.ROMAN_URDU -> "Tamam Tabqaat"
  }

  fun selectNarratorToView(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Select a narrator from the list to examine scholarly evaluations and volume citations."
    Language.ARABIC -> "اختر راوياً من القائمة لمعاينة نصوص الجرح والتعديل مع أرقام الأجزاء والصفحات."
    Language.ROMAN_URDU -> "Fahrist se kisi rawi ka intekhab karein taake aqwal-e-aimma aur jild o safha dekh sakein."
  }

  fun scholarlyEvaluationsTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Scholarly Jarh wa Ta'dil Citations"
    Language.ARABIC -> "أقوال أئمة الجرح والتعديل وتوثيقها"
    Language.ROMAN_URDU -> "Aimma-e-Jarh wa Ta'deel ke Aqwal o Hawala Jaat"
  }

  fun volume(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Vol"
    Language.ARABIC -> "ج"
    Language.ROMAN_URDU -> "Jild"
  }

  fun page(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Page"
    Language.ARABIC -> "ص"
    Language.ROMAN_URDU -> "Safha"
  }

  fun centralLibraryHeader(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Central Islamic Reference Library"
    Language.ARABIC -> "خزانة كتب الرجال المركزية"
    Language.ROMAN_URDU -> "Markazi Kutub Khana Asma-ur-Rijal"
  }

  fun textPdfOnlyRule(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Only text-based Arabic PDFs are indexed. Image-only scans are rejected to preserve volume/page reference precision."
    Language.ARABIC -> "يتم اعتماد ملفات PDF النصية فقط للحفاظ على دقة أرقام الصفحات والأجزاء، ويُستبعد المسح الصوري المفتقر للنص."
    Language.ROMAN_URDU -> "Sirf text-based Arabic PDFs shamil kiye jate hain taake jild o safha ki sanad bilkul mehfooz rahe."
  }

  // Bookmarks & History
  fun bookmarksTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Bookmarked Narrators"
    Language.ARABIC -> "الرواة المحفوظون"
    Language.ROMAN_URDU -> "Mehfooz shuda Ruwaat"
  }

  fun bookmarksEmpty(lang: Language): String = when (lang) {
    Language.ENGLISH -> "No bookmarked narrators yet. Tap the bookmark icon on any narrator profile to save."
    Language.ARABIC -> "لا يوجد رواة محفوظون بعد. اضغط على أيقونة الإشارة المرجعية لحفظ الراوي."
    Language.ROMAN_URDU -> "Abhi koi rawi mehfooz nahi kiya gaya. Mehfooz karne ke liye bookmark icon dabayein."
  }

  fun searchHistoryTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Search History"
    Language.ARABIC -> "سجل عمليات البحث"
    Language.ROMAN_URDU -> "Talash ki Tareekh"
  }

  fun clearHistory(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Clear History"
    Language.ARABIC -> "مسح السجل"
    Language.ROMAN_URDU -> "Tareekh Saaf Karein"
  }

  fun historyEmpty(lang: Language): String = when (lang) {
    Language.ENGLISH -> "No previous searches found."
    Language.ARABIC -> "لا توجد عمليات بحث سابقة."
    Language.ROMAN_URDU -> "Pehle ki koi talash mojood nahi."
  }

  // Profile
  fun profileTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Researcher Profile"
    Language.ARABIC -> "ملف الباحث"
    Language.ROMAN_URDU -> "Muhaqqiq Profile"
  }

  fun uiPreviewNotice(lang: Language): String = when (lang) {
    Language.ENGLISH -> "UI Preview Session: User research state is stored in your local session. Scholarly evidence strictly originates from verified classical sources."
    Language.ARABIC -> "جلسة معاينة: بيانات جلسة الباحث محلية ومفصولة تماماً عن النصوص العلمية الموثقة من أمهات الكتب."
    Language.ROMAN_URDU -> "UI Preview Session: User ka research session local hai, jabke asal asnaad verified kutub se aati hain."
  }

  // Settings
  fun appearanceTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Appearance & Theme"
    Language.ARABIC -> "المظهر والسمة"
    Language.ROMAN_URDU -> "Theme aur Rang"
  }

  fun languageTitle(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Application Language"
    Language.ARABIC -> "لغة التطبيق"
    Language.ROMAN_URDU -> "App ki Zaban"
  }

  fun themeDark(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Deep Navy (Dark Mode)"
    Language.ARABIC -> "الكحلي الداكن والذهبي (الوضع الليلي)"
    Language.ROMAN_URDU -> "Deep Navy (Dark Mode)"
  }

  fun themeLight(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Crisp Academic (Light Mode)"
    Language.ARABIC -> "الأكاديمي الفاتح (الوضع النهاري)"
    Language.ROMAN_URDU -> "Academic Light Mode"
  }

  fun themeSystem(lang: Language): String = when (lang) {
    Language.ENGLISH -> "Follow System Default"
    Language.ARABIC -> "حسب إعدادات النظام"
    Language.ROMAN_URDU -> "System Default ke mutabiq"
  }
}
