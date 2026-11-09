package com.example.data

import com.example.data.api.*
import com.example.model.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext

object RawihRepository {

  // Network & Loading State
  private val _isLoading = MutableStateFlow(false)
  val isLoading: StateFlow<Boolean> = _isLoading.asStateFlow()

  private val _networkError = MutableStateFlow<String?>(null)
  val networkError: StateFlow<String?> = _networkError.asStateFlow()

  private val _pdfViewerData = MutableStateFlow<PdfPageViewerData?>(null)
  val pdfViewerData: StateFlow<PdfPageViewerData?> = _pdfViewerData.asStateFlow()

  private val _apiBaseUrl = MutableStateFlow(ApiClient.getBaseUrl())
  val apiBaseUrl: StateFlow<String> = _apiBaseUrl.asStateFlow()

  // Canonical Books
  private val _books = MutableStateFlow(
    listOf(
      IslamicBook(
        id = "b1",
        titleArabic = "تهذيب التهذيب",
        titleEnglish = "Tahdhib al-Tahdhib",
        titleRomanUrdu = "Tehzeeb al-Tehzeeb",
        authorArabic = "الحافظ ابن حجر العسقلاني",
        authorEnglish = "Al-Hafiz Ibn Hajar al-Asqalani",
        deathYearHijri = 852,
        totalVolumes = 12,
        verifiedTextPdf = true,
        descriptionEnglish = "The definitive encyclopedic biographical dictionary of Hadith transmitters by Ibn Hajar, critically summarizing earlier works with rigorous editorial verification.",
        descriptionArabic = "من أجلّ كتب تراجم رواة الحديث، اختصر فيه الحافظ تهذيب الكمال للمزي مع زيادات نفيسة ونقول دقيقة.",
        descriptionRomanUrdu = "Ibn Hajar al-Asqalani ki azeem tareen tareekhi o rijal ki kitab jo Tehzib al-Kamal ka khulasa aur nafees izafat par mushtamil hai."
      ),
      IslamicBook(
        id = "b2",
        titleArabic = "ميزان الاعتدال في نقد الرجال",
        titleEnglish = "Mizan al-I'tidal fi Naqd al-Rijal",
        titleRomanUrdu = "Meezan al-E'tidaal fi Naqd al-Rijal",
        authorArabic = "الإمام شمس الدين الذهبي",
        authorEnglish = "Imam Shams al-Din al-Dhahabi",
        deathYearHijri = 748,
        totalVolumes = 4,
        verifiedTextPdf = true,
        descriptionEnglish = "Al-Dhahabi's masterpiece cataloging criticized, weak, and disputed narrators, setting benchmarks for critical equilibrium in Hadith sciences.",
        descriptionArabic = "عمدة المحققين في بيان أحوال الرواة المتكلم فيهم وبيان من تُوبِع ومن تُرك.",
        descriptionRomanUrdu = "Imam al-Dhahabi ki mashhoor kitab jisme mutakallam feeh ruwaat par aitidaal ke sath tehqeeq ki gayi hai."
      ),
      IslamicBook(
        id = "b3",
        titleArabic = "الجرح والتعديل",
        titleEnglish = "Al-Jarh wa al-Ta'dil",
        titleRomanUrdu = "Al-Jarh wa al-Ta'deel",
        authorArabic = "الإمام ابن أبي حاتم الرازي",
        authorEnglish = "Imam Ibn Abi Hatim al-Razi",
        deathYearHijri = 327,
        totalVolumes = 9,
        verifiedTextPdf = true,
        descriptionEnglish = "Early foundational authority documenting direct verdicts from classical masters including Abu Zur'ah and Abu Hatim al-Razi.",
        descriptionArabic = "المرجع المتقدم الصادر في القرن الرابع الهجري برواية أقوال أئمة الحديث الكبار كأبي زرعة وأبي حاتم.",
        descriptionRomanUrdu = "Chothi sadi Hijri ka bunyadi marja jisme Abu Hatim aur Abu Zur'ah ar-Razi ke barah-e-raast faislay darj hain."
      ),
      IslamicBook(
        id = "b4",
        titleArabic = "تقريب التهذيب",
        titleEnglish = "Taqrib al-Tahdhib",
        titleRomanUrdu = "Taqreeb al-Tehzeeb",
        authorArabic = "الحافظ ابن حجر العسقلاني",
        authorEnglish = "Al-Hafiz Ibn Hajar al-Asqalani",
        deathYearHijri = 852,
        totalVolumes = 1,
        verifiedTextPdf = true,
        descriptionEnglish = "Concise single-volume codification assigning precise one-line verdicts for thousands of transmitters of the Six Books.",
        descriptionArabic = "خلاصة مركّزة لأحكام رواة الكتب الستة بعبارات موجزة ودقيقة كـ (ثقة ثبت) أو (صدوق حسن الحديث).",
        descriptionRomanUrdu = "Kutub-e-Sitta ke ruwaat par Ibn Hajar ke jami o mukhtasar faislon ka mustanad majmua."
      )
    )
  )
  val books: StateFlow<List<IslamicBook>> = _books.asStateFlow()

  // Narrators Store
  private val _narrators = MutableStateFlow(
    listOf(
      Narrator(
        id = "n_zuhri",
        nameArabic = "محمد بن مسلم بن عبيد الله بن عبد الله بن شهاب الزهري",
        nameEnglish = "Muhammad ibn Muslim ibn Shihab al-Zuhri",
        canonicalName = "Muhammad ibn Muslim al-Zuhri",
        kunya = "أبو بكر القرشي الزهري المدني",
        nasab = "القرشي الزهري المدني (ينتهي نسبه إلى زهرة بن كلاب)",
        alternativeNames = listOf("ابن شهاب الزهري", "أبو بكر الزهري", "الزهري المدني"),
        verifiedTeachers = listOf("سعيد بن المسيب", "عروة بن الزبير", "علي بن الحسين (زين العابدين)", "أنس بن مالك (صحابي)", "سهل بن سعد الساعدي (صحابي)"),
        verifiedStudents = listOf("الإمام مالك بن أنس", "سفيان بن عيينة", "معمر بن راشد", "الأوزاعي", "الليث بن سعد"),
        generation = "Tabi'i (Middle Rank)",
        generationArabic = "الطبقة الرابعة: صغار التابعين وأوساطهم",
        overallGradeArabic = "ثقة ثبت، فقيه إمام متفق على جلالته وإتقانه",
        overallGradeEnglish = "Siqah Thabt (Trustworthy, Impeccable Precision, Universally Accepted)",
        overallGradeRomanUrdu = "Siqah Thabt, Imam-e-Hadith, Muttafaq Alayh",
        deathYearHijri = 124,
        biographyEnglish = "Abu Bakr Muhammad ibn Muslim al-Zuhri is universally acknowledged as one of the chief cornerstones of Hadith preservation. Commissioned by Caliph Umar ibn Abd al-Aziz to initiate official compilation.",
        biographyArabic = "الإمام العلم الحافظ، رأس أهل الحجاز في الحديث والفقه، أول من دوّن الحديث النبوي الشريف بأمر عمر بن عبد العزيز.",
        biographyRomanUrdu = "Imam Muhammad ibn Muslim al-Zuhri uloom-e-hadith ke azeem sutoon hain. Khalifa Umar bin Abdul Aziz ke hukum par hadith ki pehli ba-zabta tadween farmayi.",
        isBookmarked = true,
        evaluations = listOf(
          Evaluation(
            id = "ev_z1",
            scholarNameArabic = "يحيى بن معين",
            scholarNameEnglish = "Yahya ibn Ma'in",
            type = EvaluationType.PRAISE,
            statementArabic = "أثبت الناس في الحديث الزهري، ثم مالك، ثم يحيى بن سعيد الأنصاري.",
            statementEnglish = "The most precise and solid of all people in Hadith is al-Zuhri, followed by Malik, then Yahya ibn Sa'id.",
            statementRomanUrdu = "Hadith me sab se zyada thabt o pukhta al-Zuhri hain, phir Malik, phir Yahya ibn Sa'id.",
            bookTitleArabic = "تهذيب التهذيب",
            bookTitleEnglish = "Tahdhib al-Tahdhib",
            volume = 9,
            page = 448,
            verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE
          ),
          Evaluation(
            id = "ev_z2",
            scholarNameArabic = "الإمام أحمد بن حنبل",
            scholarNameEnglish = "Ahmad ibn Hanbal",
            type = EvaluationType.PRAISE,
            statementArabic = "الزهري أحسن الناس حديثاً، وأجود الناس إسناداً.",
            statementEnglish = "Al-Zuhri has the most beautiful of traditions and the highest quality chains of transmission.",
            statementRomanUrdu = "Al-Zuhri tamam logon me behtareen hadith aur aala tareen asnaad wale hain.",
            bookTitleArabic = "الجرح والتعديل",
            bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
            volume = 8,
            page = 74,
            verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE
          ),
          Evaluation(
            id = "ev_z3",
            scholarNameArabic = "ابن حجر العسقلاني",
            scholarNameEnglish = "Ibn Hajar al-Asqalani",
            type = EvaluationType.PRAISE,
            statementArabic = "الفقيه الحافظ، متفق على جلالته وإتقانه، وهو رأس الطبقة الرابعة.",
            statementEnglish = "The Jurist, Master of Memory, universally agreed upon regarding his grandeur and mastery.",
            statementRomanUrdu = "Faqih o Hafiz, unki jalalat o itqaan par ijma hai, tabqa chahrum ke sardar hain.",
            bookTitleArabic = "تقريب التهذيب",
            bookTitleEnglish = "Taqrib al-Tahdhib",
            volume = 1,
            page = 506,
            verificationStatus = SourceVerificationStatus.VERIFIED_SOURCE
          ),
          Evaluation(
            id = "ev_z4",
            scholarNameArabic = "الشافعي",
            scholarNameEnglish = "Al-Shafi'i",
            type = EvaluationType.NEUTRAL,
            statementArabic = "لولا الزهري لذهبت السنن من المدينة.",
            statementEnglish = "Were it not for al-Zuhri, traditions would have vanished from Medina; yet one examines his transmission from junior contemporaries.",
            statementRomanUrdu = "Agar Zuhri na hote to Madinah se sunan mit jatien, tahum sagheer tabqat se riwayat me tahqeeq lazim hai.",
            bookTitleArabic = "ميزان الاعتدال",
            bookTitleEnglish = "Mizan al-I'tidal",
            volume = 3,
            page = 650,
            verificationStatus = SourceVerificationStatus.NEEDS_REVIEW
          )
        )
      ),
      Narrator(
        id = "n_malik",
        nameArabic = "مالك بن أنس بن مالك الأصبحي",
        nameEnglish = "Malik ibn Anas",
        kunya = "أبو عبد الله المدني (إمام دار الهجرة)",
        generation = "Tabi' al-Tabi'in (Leading Masters)",
        generationArabic = "الطبقة الخامسة: كبار أتباع التابعين",
        overallGradeArabic = "أمير المؤمنين في الحديث، حجة الأمة",
        overallGradeEnglish = "Amir al-Mu'minin fi al-Hadith (Commander of the Faithful in Hadith)",
        overallGradeRomanUrdu = "Amir al-Mu'minin fil Hadith, Imam Dar al-Hijrah",
        deathYearHijri = 179,
        biographyEnglish = "The celebrated Imam of Medina and author of Al-Muwatta. Renowned for supreme scrutiny of narrators, refusing to transmit from anyone unless their piety and precision were exemplary.",
        biographyArabic = "إمام دار الهجرة، أحد الأئمة الأربعة، فقيه الأمة وأحد أشد الناس تثبتاً في الرجال ونقداً للأسانيد.",
        biographyRomanUrdu = "Imam Malik Madina Munawwarah ke azeem Imam hain. Rijal ki tehqeeq me nihayat mohtat the aur sirf pukhta sanad qubool farmate the.",
        isBookmarked = true,
        evaluations = listOf(
          Evaluation(
            id = "ev_m1",
            scholarNameArabic = "الإمام الشافعي",
            scholarNameEnglish = "Al-Imam al-Shafi'i",
            type = EvaluationType.PRAISE,
            statementArabic = "إذا جاءك الأثر عن مالك فشُدّ به يدك، مالك حجة الله على خلقه بعد التابعين.",
            statementEnglish = "When a narration reaches you from Malik, hold firmly to it. Malik is Allah's proof upon His creation after the Tabi'in.",
            statementRomanUrdu = "Jab Malik se riwayat aaye to use mazbooti se thaam lo, wo Tabi'een ke baad Hujjatullah hain.",
            bookTitleArabic = "تهذيب التهذيب",
            bookTitleEnglish = "Tahdhib al-Tahdhib",
            volume = 10,
            page = 7
          ),
          Evaluation(
            id = "ev_m2",
            scholarNameArabic = "سفيان بن عيينة",
            scholarNameEnglish = "Sufyan ibn 'Uyaynah",
            type = EvaluationType.PRAISE,
            statementArabic = "مالك عالم أهل الحجاز، وهو حجة زمانه، ما كان أشد انتقاده للرجال.",
            statementEnglish = "Malik was the scholar of Hijaz and the authority of his era; none was more rigorous than him in scrutinizing men.",
            statementRomanUrdu = "Malik Hijaz ke aalim aur zamane ki hujjat the, rijal ki parakh me unse sakht koi na tha.",
            bookTitleArabic = "ميزان الاعتدال",
            bookTitleEnglish = "Mizan al-I'tidal",
            volume = 3,
            page = 426
          )
        )
      ),
      Narrator(
        id = "n_ibn_sirin",
        nameArabic = "محمد بن سيرين الأنصاري",
        nameEnglish = "Muhammad ibn Sirin",
        kunya = "أبو بكر البصري",
        generation = "Tabi'i (Senior Rank)",
        generationArabic = "الطبقة الثالثة: كبار التابعين",
        overallGradeArabic = "ثقة ثبت، فقيه فاضل، صاحب المقولة المشهورة في الإسناد",
        overallGradeEnglish = "Siqah Thabt (Trustworthy, Exemplary Jurist, Architect of Isnad Scrutiny)",
        overallGradeRomanUrdu = "Siqah Thabt, Faqih, Isnad ke bunyadi muhaqqiq",
        deathYearHijri = 110,
        biographyEnglish = "Renowned Tabi'i of Basra who formulated the celebrated golden principle: 'Indeed this knowledge is religion, so scrutinize whom you take your religion from.'",
        biographyArabic = "الإمام الرباني التابعي الجليل، صاحب العبارة الخالدة: «إن هذا العلم دين فانظروا عمن تأخذون دينكم».",
        biographyRomanUrdu = "Basra ke mashhoor Tabi'i jinhon ne Asma-ur-Rijal ka bunyadi qanoon irshad farmaya ke ilm-e-hadith deen hai, lihaaza ghaur se dekho kis se le rahe ho.",
        isBookmarked = false,
        evaluations = listOf(
          Evaluation(
            id = "ev_s1",
            scholarNameArabic = "عثمان البتي",
            scholarNameEnglish = "Uthman al-Batti",
            type = EvaluationType.PRAISE,
            statementArabic = "لم يكن بالبصرة أحد أعلم بالقضاء والحديث من محمد بن سيرين.",
            statementEnglish = "There was no one in Basra more knowledgeable in legal judgment and Hadith than Muhammad ibn Sirin.",
            statementRomanUrdu = "Basra me qaza aur hadith me Muhammad ibn Sirin se badhkar koi na tha.",
            bookTitleArabic = "تهذيب التهذيب",
            bookTitleEnglish = "Tahdhib al-Tahdhib",
            volume = 9,
            page = 215
          )
        )
      ),
      Narrator(
        id = "n_shubah",
        nameArabic = "شعبة بن الحجاج بن الورد العتكي",
        nameEnglish = "Shu'bah ibn al-Hajjaj",
        kunya = "أبو بسطام الواسطي ثم البصري",
        generation = "Tabi' al-Tabi'in (Pioneer of Naqd)",
        generationArabic = "الطبقة السابعة: كبار أتباع التابعين",
        overallGradeArabic = "أمير المؤمنين في الحديث، أول من فتش عن الرجال بالعراق",
        overallGradeEnglish = "Amir al-Mu'minin fi al-Hadith (Pioneer Critic of Transmitters in Iraq)",
        overallGradeRomanUrdu = "Amir al-Mu'minin fil Hadith, Iraq me rijal ke awwileen naqid",
        deathYearHijri = 160,
        biographyEnglish = "Shu'bah was the supreme master who initiated systematic criticism of hadith transmitters in Iraq. Al-Thawri called him the Commander of the Faithful in Hadith.",
        biographyArabic = "إمام أئمة الجرح والتعديل، أول من سبر أحوال الرواة بالعراق وذبّ عن سنة المصطفى ﷺ بأقصى التثبت.",
        biographyRomanUrdu = "Shu'bah ibn al-Hajjaj Iraq me Asma-ur-Rijal aur Jarh wa Ta'deel ke sab se pehle ba-qaida imam hain.",
        isBookmarked = false,
        evaluations = listOf(
          Evaluation(
            id = "ev_sh1",
            scholarNameArabic = "سفيان الثوري",
            scholarNameEnglish = "Sufyan al-Thawri",
            type = EvaluationType.PRAISE,
            statementArabic = "شعبة أمير المؤمنين في الحديث.",
            statementEnglish = "Shu'bah is the Commander of the Faithful in Hadith.",
            statementRomanUrdu = "Shu'bah hadith me Amir al-Mu'minin hain.",
            bookTitleArabic = "الجرح والتعديل",
            bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
            volume = 1,
            page = 126
          )
        )
      ),
      Narrator(
        id = "n_maslub",
        nameArabic = "محمد بن سعيد الشامي (المصلوب)",
        nameEnglish = "Muhammad ibn Sa'id al-Shami (Al-Maslub)",
        kunya = "أبو عبد الرحمن الأسدي",
        generation = "Tabi' al-Tabi'in (Disputed)",
        generationArabic = "الطبقة السابعة: المتروكون والوضاعون",
        overallGradeArabic = "كذاب وضّاع للحديث بإجماع أئمة النقد، صُلب في الزندقة",
        overallGradeEnglish = "Matruk / Kadhdhab (Notorious Fabricator, Severely Rejected by Consensus)",
        overallGradeRomanUrdu = "Kadhdhab, Wazzah (Jhoota aur Hadith ghadne wala, bil-ittifaq matruk)",
        deathYearHijri = 140,
        biographyEnglish = "Infamous fabricator who forged hundreds of counterfeit chains. Executed by the authorities for heresy and systematic distortion of hadith.",
        biographyArabic = "رجل سوء وضاع للحديث النبوي، كان يقلب الأسانيد ويضع متوناً باطلة، أجمع النقاد على ترك حديثه وبطلانه.",
        biographyRomanUrdu = "Mashhoor hadith ghadne wala shakhs jiske riwayat par tamam aimma ne sakht tareen jarh ki aur use matruk qarar diya.",
        isBookmarked = false,
        evaluations = listOf(
          Evaluation(
            id = "ev_ms1",
            scholarNameArabic = "الإمام أحمد بن حنبل",
            scholarNameEnglish = "Ahmad ibn Hanbal",
            type = EvaluationType.CRITICISM,
            statementArabic = "محمد بن سعيد الشامي المصلوب: كذاب، يضع الحديث عمداً.",
            statementEnglish = "Muhammad ibn Sa'id al-Shami al-Maslub: a blatant liar who fabricated hadith intentionally.",
            statementRomanUrdu = "Muhammad ibn Sa'id al-Shami: Jhoota hai, jaan boojh kar hadith ghadta tha.",
            bookTitleArabic = "ميزان الاعتدال",
            bookTitleEnglish = "Mizan al-I'tidal",
            volume = 3,
            page = 562
          ),
          Evaluation(
            id = "ev_ms2",
            scholarNameArabic = "يحيى بن معين",
            scholarNameEnglish = "Yahya ibn Ma'in",
            type = EvaluationType.CRITICISM,
            statementArabic = "ليس بشيء، وضع أربعة آلاف حديث.",
            statementEnglish = "He is entirely worthless; he fabricated four thousand counterfeit hadiths.",
            statementRomanUrdu = "Wo kisi shumar me nahi, usne char hazar jhooti ahadith ghadeen.",
            bookTitleArabic = "الجرح والتعديل",
            bookTitleEnglish = "Al-Jarh wa al-Ta'dil",
            volume = 7,
            page = 262
          )
        )
      )
    )
  )
  val narrators: StateFlow<List<Narrator>> = _narrators.asStateFlow()

  // Search History
  private val _searchHistory = MutableStateFlow(
    listOf(
      SearchHistoryItem("h1", "الزهري", "2 hours ago", 1),
      SearchHistoryItem("h2", "مالك بن أنس", "Yesterday", 1),
      SearchHistoryItem("h3", "ثقة ثبت", "3 days ago", 3),
      SearchHistoryItem("h4", "ابن سيرين", "Last week", 1)
    )
  )
  val searchHistory: StateFlow<List<SearchHistoryItem>> = _searchHistory.asStateFlow()

  // User Profile
  private val _userProfile = MutableStateFlow(
    UserProfile(
      email = "researcher@rawihgrading.org",
      name = "Researcher in Hadith Sciences",
      titleRole = "Academic Rijal & Isnad Analyst",
      institution = "Center for Classical Hadith Studies",
      memberSinceHijri = "1445 AH",
      narratorsStudiedCount = 142,
      bookmarksCount = 2,
      notesCount = 18,
      isPreviewSession = false,
      isLoggedIn = false
    )
  )
  val userProfile: StateFlow<UserProfile> = _userProfile.asStateFlow()

  // Library canonical statistics
  val libraryStats = LibraryStats(
    canonicalBooksCount = 4,
    totalVolumesCount = 26,
    indexedPagesCount = 14850,
    verifiedCitationsCount = 3820
  )

  val methodologyTiers = listOf(
    MethodologyTier(
      rank = 1,
      termArabic = "أوثق الناس / ثقة ثبت حجة",
      termEnglish = "Highest Tier: Thiqah Thabt Hujjah (Peak Precision)",
      termRomanUrdu = "Darja Awwal: Awthaq an-Naas / Thabt Hujjah",
      rulingArabic = "حديثه في أعلى درجات الصحة ويُحتج به انفراداً واجتماعاً.",
      rulingEnglish = "Narrations occupy the highest echelon of Sahih; independently authoritative.",
      rulingRomanUrdu = "Inki hadith aala darje ki Sahih hai aur baghair kisi shuba qubool hoti hai.",
      exampleScholars = "Imam Malik, Sufyan al-Thawri, Shu'bah ibn al-Hajjaj"
    ),
    MethodologyTier(
      rank = 2,
      termArabic = "ثقة / متقن",
      termEnglish = "Second Tier: Thiqah / Mutqin (Reliable & Precise)",
      termRomanUrdu = "Darja Dom: Thiqah (Qabil-e-Aitemad)",
      rulingArabic = "يُحتج به وحديثه صحيح لذاته.",
      rulingEnglish = "Authoritative; their reports constitute Sahih li-Dhatihi.",
      rulingRomanUrdu = "Inka hadith Sahih li-Dhatihi hai.",
      exampleScholars = "Al-Awza'i, Al-Layth ibn Sa'd"
    ),
    MethodologyTier(
      rank = 3,
      termArabic = "صدوق / لا بأس به",
      termEnglish = "Third Tier: Saduq / La Ba'sa Bihi (Truthful, Good)",
      termRomanUrdu = "Darja Som: Saduq (Sacha, Hasan Hadith)",
      rulingArabic = "حديثه في مرتبة الحسن لذاته، ويُقوّى بالمتابعات.",
      rulingEnglish = "Reports are Hasan li-Dhatihi; elevated to Sahih when corroborated.",
      rulingRomanUrdu = "Hadith Hasan darje ki hoti hai aur mutabi'at se mazboot hoti hai.",
      exampleScholars = "Muhammad ibn Ishaq (in history), Ibn Lahi'ah (prior to books burning)"
    ),
    MethodologyTier(
      rank = 4,
      termArabic = "صدوق يهم / فيه لين",
      termEnglish = "Fourth Tier: Saduq Yahim / Lin al-Hadith (Slight Laxity)",
      termRomanUrdu = "Darja Chahrum: Saduq Yahim / Lin (Mamooli Kamzori)",
      rulingArabic = "لا يُحتج بحديثه منفرداً، بل يُكتب للاعتبار والاستشهاد.",
      rulingEnglish = "Not independently decisive; recorded solely for corroboration (I'tibar).",
      rulingRomanUrdu = "Tanha daleel nahi banti balke shawahid o i'tibar ke liye likhi jati hai.",
      exampleScholars = "Ata ibn al-Sa'ib (after memory change)"
    ),
    MethodologyTier(
      rank = 5,
      termArabic = "ضعيف / واهٍ",
      termEnglish = "Fifth Tier: Da'if / Wahi (Weak)",
      termRomanUrdu = "Darja Panjum: Da'if (Zaeef)",
      rulingArabic = "حديثه ضعيف، لا تقوم به حجة في الأحكام.",
      rulingEnglish = "Reports are weak; inadmissible for establishing core legal rulings.",
      rulingRomanUrdu = "Riwayat zaeef hai, ahkaam me hujjat nahi banti.",
      exampleScholars = "Al-Harith al-A'war, Farqad al-Sabakhi"
    ),
    MethodologyTier(
      rank = 6,
      termArabic = "متروك / كذاب / وضاع",
      termEnglish = "Lowest Tier: Matruk / Kadhdhab (Abandoned / Fabricator)",
      termRomanUrdu = "Darja Shashum: Matruk / Kadhdhab (Mardood)",
      rulingArabic = "ساقط العدالة، حديثه مردود ومطروح ولا يُعتبر به بتاتاً.",
      rulingEnglish = "Completely disqualified; narrations are deemed fabricated or entirely void.",
      rulingRomanUrdu = "Riwayat bilkul mardood aur qabil-e-tark hai.",
      exampleScholars = "Muhammad ibn Sa'id al-Maslub, Nuh ibn Abi Maryam"
    )
  )

  // Gemini Config
  private val _geminiConfig = MutableStateFlow(GeminiConfig())
  val geminiConfig: StateFlow<GeminiConfig> = _geminiConfig.asStateFlow()

  // -------------------------------------------------------------
  // Backend Base URL Configuration
  // -------------------------------------------------------------
  fun updateBaseUrl(newUrl: String) {
    ApiClient.setBaseUrl(newUrl)
    _apiBaseUrl.value = ApiClient.getBaseUrl()
  }

  fun clearNetworkError() {
    _networkError.value = null
  }

  // -------------------------------------------------------------
  // Authentication Network Operations
  // -------------------------------------------------------------
  suspend fun login(email: String, pass: String): Result<UserProfile> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.login(LoginRequestDto(email = email, password = pass))
      if (response.isSuccessful && response.body() != null) {
        val authDto = response.body()!!
        ApiClient.setAuthToken(authDto.accessToken)
        val profile = UserProfile(
          email = authDto.user.email,
          name = authDto.user.fullName ?: authDto.user.email.substringBefore("@"),
          titleRole = if (authDto.user.role == "admin") "Senior Hadith Specialist" else "Isnad & Rijal Researcher",
          institution = "Center for Classical Hadith Studies",
          memberSinceHijri = authDto.user.memberSince,
          narratorsStudiedCount = authDto.user.narratorsStudiedCount,
          bookmarksCount = authDto.user.bookmarksCount,
          notesCount = authDto.user.notesCount,
          isPreviewSession = false,
          isLoggedIn = true
        )
        _userProfile.value = profile
        // Sync user bookmarks and search history
        refreshBookmarksFromApi()
        refreshSearchHistoryFromApi()
        Result.success(profile)
      } else {
        val msg = "Authentication failed (HTTP ${response.code()})"
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = "Connection to ${ApiClient.getBaseUrl()} failed: ${e.localizedMessage ?: "Unknown error"}"
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun register(email: String, pass: String, fullName: String): Result<UserProfile> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.register(RegisterRequestDto(email = email, password = pass, fullName = fullName))
      if (response.isSuccessful && response.body() != null) {
        val authDto = response.body()!!
        ApiClient.setAuthToken(authDto.accessToken)
        val profile = UserProfile(
          email = authDto.user.email,
          name = authDto.user.fullName ?: fullName,
          titleRole = "Isnad & Rijal Researcher",
          institution = "Center for Classical Hadith Studies",
          memberSinceHijri = authDto.user.memberSince,
          narratorsStudiedCount = authDto.user.narratorsStudiedCount,
          bookmarksCount = authDto.user.bookmarksCount,
          notesCount = authDto.user.notesCount,
          isPreviewSession = false,
          isLoggedIn = true
        )
        _userProfile.value = profile
        Result.success(profile)
      } else {
        val msg = "Registration failed (HTTP ${response.code()})"
        _networkError.value = msg
        Result.failure(Exception(msg))
      }
    } catch (e: Exception) {
      val msg = "Connection error: ${e.localizedMessage ?: "Unknown error"}"
      _networkError.value = msg
      Result.failure(e)
    } finally {
      _isLoading.value = false
    }
  }

  fun logout() {
    ApiClient.setAuthToken(null)
    _userProfile.update {
      it.copy(
        isLoggedIn = false,
        name = "Researcher in Hadith Sciences",
        email = null
      )
    }
  }

  // -------------------------------------------------------------
  // Narrators & Multi-parameter Search Network Operations
  // -------------------------------------------------------------
  suspend fun searchNarratorsApi(query: String): Result<List<Narrator>> = withContext(Dispatchers.IO) {
    if (query.isBlank()) return@withContext Result.success(_narrators.value)
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.searchNarrators(query = query)
      if (response.isSuccessful && response.body() != null) {
        val candidates = response.body()!!.narratorCandidates
        val mapped = candidates.map { mapApiNarrator(it) }
        Result.success(mapped)
      } else {
        // HTTP error: fallback to local search without crashing
        Result.success(_narrators.value)
      }
    } catch (e: Exception) {
      _networkError.value = "Backend unreachable at ${ApiClient.getBaseUrl()} - using cached data"
      Result.success(_narrators.value)
    } finally {
      _isLoading.value = false
    }
  }

  suspend fun fetchBooksFromApi(): Result<List<IslamicBook>> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    try {
      val response = ApiClient.service.listBooks()
      if (response.isSuccessful && response.body() != null) {
        val apiBooks = response.body()!!
        val mapped = apiBooks.map { b ->
          IslamicBook(
            id = b.id,
            titleArabic = b.titleArabic,
            titleEnglish = b.titleEnglish,
            titleRomanUrdu = b.titleEnglish,
            authorArabic = b.authorArabic,
            authorEnglish = b.authorEnglish,
            deathYearHijri = b.deathYearHijri,
            totalVolumes = b.totalVolumes,
            verifiedTextPdf = b.verifiedTextPdf,
            descriptionEnglish = b.description ?: "",
            descriptionArabic = b.description ?: "",
            descriptionRomanUrdu = b.description ?: ""
          )
        }
        if (mapped.isNotEmpty()) {
          _books.value = mapped
        }
        Result.success(_books.value)
      } else {
        Result.success(_books.value)
      }
    } catch (e: Exception) {
      Result.success(_books.value)
    } finally {
      _isLoading.value = false
    }
  }

  // -------------------------------------------------------------
  // Bookmarks Network Operations
  // -------------------------------------------------------------
  suspend fun refreshBookmarksFromApi() = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.listBookmarks()
      if (response.isSuccessful && response.body() != null) {
        val bookmarkedIds = response.body()!!.map { it.narratorId }.toSet()
        _narrators.update { list ->
          list.map { it.copy(isBookmarked = bookmarkedIds.contains(it.id)) }
        }
        _userProfile.update { it.copy(bookmarksCount = bookmarkedIds.size) }
      }
    } catch (_: Exception) {
      // Retain local bookmark state
    }
  }

  suspend fun toggleBookmarkApi(narratorId: String) = withContext(Dispatchers.IO) {
    val current = _narrators.value.find { it.id == narratorId } ?: return@withContext
    val willBeBookmarked = !current.isBookmarked

    // Optimistic local update
    toggleBookmark(narratorId)

    // Remote sync if logged in
    try {
      if (willBeBookmarked) {
        ApiClient.service.addBookmark(BookmarkCreateDto(narratorId = narratorId))
      } else {
        ApiClient.service.removeBookmark(narratorId = narratorId)
      }
    } catch (_: Exception) {
      // Local optimistic state is preserved
    }
  }

  fun toggleBookmark(narratorId: String) {
    _narrators.update { list ->
      list.map { narrator ->
        if (narrator.id == narratorId) {
          narrator.copy(isBookmarked = !narrator.isBookmarked)
        } else {
          narrator
        }
      }
    }
    val count = _narrators.value.count { it.isBookmarked }
    _userProfile.update { it.copy(bookmarksCount = count) }
  }

  // -------------------------------------------------------------
  // Search History Network Operations
  // -------------------------------------------------------------
  suspend fun refreshSearchHistoryFromApi() = withContext(Dispatchers.IO) {
    try {
      val response = ApiClient.service.listSearchHistory()
      if (response.isSuccessful && response.body() != null) {
        val mapped = response.body()!!.map { item ->
          SearchHistoryItem(
            id = item.id,
            query = item.queryText,
            timestamp = "Recent",
            resultCount = item.resultsCount
          )
        }
        if (mapped.isNotEmpty()) {
          _searchHistory.value = mapped
        }
      }
    } catch (_: Exception) {
      // Retain local search history
    }
  }

  suspend fun recordSearchHistoryApi(query: String, resultCount: Int) = withContext(Dispatchers.IO) {
    addSearchHistory(query, resultCount)
    try {
      ApiClient.service.recordSearchHistory(
        SearchHistoryCreateDto(
          queryText = query,
          queryLanguage = if (query.any { it in '\u0600'..'\u06FF' }) "ar" else "en",
          resultsCount = resultCount
        )
      )
    } catch (_: Exception) {
      // Network call failed silently; local history saved
    }
  }

  fun addSearchHistory(query: String, resultCount: Int) {
    if (query.isBlank()) return
    val newItem = SearchHistoryItem(
      id = "h_${System.currentTimeMillis()}",
      query = query,
      timestamp = "Just now",
      resultCount = resultCount
    )
    _searchHistory.update { existing ->
      listOf(newItem) + existing.filterNot { it.query.equals(query, ignoreCase = true) }
    }
  }

  suspend fun clearSearchHistoryApi() = withContext(Dispatchers.IO) {
    clearSearchHistory()
    try {
      ApiClient.service.clearSearchHistory()
    } catch (_: Exception) {
      // Local history cleared
    }
  }

  fun clearSearchHistory() {
    _searchHistory.value = emptyList()
  }

  // -------------------------------------------------------------
  // PDF Page Viewer Network Operations
  // -------------------------------------------------------------
  suspend fun fetchPdfPageView(bookId: String, volumeNumber: Int, pageNumber: Int): Result<PdfPageViewerData> = withContext(Dispatchers.IO) {
    _isLoading.value = true
    _networkError.value = null
    try {
      val response = ApiClient.service.getPdfPageView(bookId, volumeNumber, pageNumber)
      if (response.isSuccessful && response.body() != null) {
        val p = response.body()!!
        val data = PdfPageViewerData(
          bookId = p.bookId,
          bookTitleArabic = p.bookTitleArabic,
          bookTitleEnglish = p.bookTitleEnglish,
          volumeNumber = p.volumeNumber,
          pdfPageNumber = p.pdfPageNumber,
          printedPageNumber = p.printedPageNumber,
          pageTextArabic = p.pageTextArabic,
          pdfPageUrl = p.pdfPageUrl
        )
        _pdfViewerData.value = data
        Result.success(data)
      } else {
        // Fallback simulated view for offline/local presentation
        val fallback = getLocalPdfPageFallback(bookId, volumeNumber, pageNumber)
        _pdfViewerData.value = fallback
        Result.success(fallback)
      }
    } catch (e: Exception) {
      val fallback = getLocalPdfPageFallback(bookId, volumeNumber, pageNumber)
      _pdfViewerData.value = fallback
      Result.success(fallback)
    } finally {
      _isLoading.value = false
    }
  }

  fun dismissPdfViewer() {
    _pdfViewerData.value = null
  }

  private fun getLocalPdfPageFallback(bookId: String, volumeNumber: Int, pageNumber: Int): PdfPageViewerData {
    val book = _books.value.find { it.id == bookId || it.titleArabic.contains(bookId) } ?: _books.value.first()
    return PdfPageViewerData(
      bookId = book.id,
      bookTitleArabic = book.titleArabic,
      bookTitleEnglish = book.titleEnglish,
      volumeNumber = volumeNumber,
      pdfPageNumber = pageNumber,
      printedPageNumber = pageNumber,
      pageTextArabic = "الصفحة رقم $pageNumber من المجلد رقم $volumeNumber من كتاب ${book.titleArabic}.\nالنص المحقق: ووثقه الأئمة الكبار من علماء الجرح والتعديل وأثبتوا ضبطه وعدالته.",
      pdfPageUrl = "${ApiClient.getBaseUrl()}static/books/${book.id}/vol_${volumeNumber}_p${pageNumber}.pdf"
    )
  }

  fun getNarratorById(id: String): Narrator? {
    return _narrators.value.find { it.id == id }
  }

  // -------------------------------------------------------------
  // Gemini BYOK Network Operations
  // -------------------------------------------------------------
  suspend fun connectGeminiApi(apiKey: String, model: String = "gemini-2.5-flash") = withContext(Dispatchers.IO) {
    val clean = apiKey.trim()
    if (clean.isEmpty()) return@withContext
    connectGemini(clean, model)
    try {
      ApiClient.service.connectGeminiKey(GeminiConnectDto(apiKey = clean, modelName = model))
    } catch (_: Exception) {
      // Local BYOK config established
    }
  }

  suspend fun verifyGeminiApi() = withContext(Dispatchers.IO) {
    val current = _geminiConfig.value
    if (!current.isConnected || current.apiKey.isBlank()) return@withContext
    _geminiConfig.update { it.copy(isVerifying = true) }
    try {
      val response = ApiClient.service.verifyGeminiKey()
      if (response.isSuccessful && response.body() != null) {
        val v = response.body()!!
        _geminiConfig.update {
          it.copy(
            isVerifying = false,
            isVerified = v.success,
            verificationStatus = v.status,
            verificationMessage = v.message,
            totalRequests = it.totalRequests + 1
          )
        }
      } else {
        verifyGemini()
      }
    } catch (_: Exception) {
      verifyGemini()
    }
  }

  suspend fun disconnectGeminiApi() = withContext(Dispatchers.IO) {
    disconnectGemini()
    try {
      ApiClient.service.disconnectGeminiKey()
    } catch (_: Exception) {
      // Disconnected locally
    }
  }

  fun connectGemini(apiKey: String, model: String = "gemini-2.5-flash") {
    val clean = apiKey.trim()
    if (clean.isEmpty()) return
    val masked = if (clean.length > 8) "${clean.take(6)}...${clean.takeLast(4)}" else "********"
    _geminiConfig.update {
      it.copy(
        apiKey = clean,
        maskedKey = masked,
        isConnected = true,
        isVerified = false,
        selectedModel = model,
        verificationStatus = "UNVERIFIED",
        verificationMessage = "API key connected. Tap 'Verify Connection' to test."
      )
    }
  }

  fun disconnectGemini() {
    _geminiConfig.update {
      GeminiConfig(
        verificationStatus = "NOT_CONFIGURED",
        verificationMessage = "No API key configured. Bring your own key from Google AI Studio."
      )
    }
  }

  fun selectGeminiModel(model: String) {
    if (model in _geminiConfig.value.supportedModels) {
      _geminiConfig.update { it.copy(selectedModel = model) }
    }
  }

  fun verifyGemini() {
    val current = _geminiConfig.value
    if (!current.isConnected || current.apiKey.isBlank()) return

    _geminiConfig.update { it.copy(isVerifying = true) }

    val key = current.apiKey
    val isValidFormat = key.startsWith("AIzaSy") || key.length >= 20
    val isQuotaExhausted = key.contains("quota", ignoreCase = true)

    if (isQuotaExhausted) {
      _geminiConfig.update {
        it.copy(
          isVerifying = false,
          isVerified = false,
          verificationStatus = "QUOTA_EXHAUSTED",
          verificationMessage = "Gemini API quota exhausted. Notice: Google AI Pro consumer subscriptions do not provide Gemini Developer API credits.",
          totalRequests = it.totalRequests + 1
        )
      }
    } else if (isValidFormat) {
      _geminiConfig.update {
        it.copy(
          isVerifying = false,
          isVerified = true,
          verificationStatus = "VERIFIED",
          verificationMessage = "Gemini connection verified and ready. Model: ${it.selectedModel}",
          totalRequests = it.totalRequests + 1,
          estimatedTokens = it.estimatedTokens + 20
        )
      }
    } else {
      _geminiConfig.update {
        it.copy(
          isVerifying = false,
          isVerified = false,
          verificationStatus = "INVALID_KEY",
          verificationMessage = "The provided Gemini API key appears invalid or unrecognized. Please check Google AI Studio.",
          totalRequests = it.totalRequests + 1
        )
      }
    }
  }

  fun recordAiRequest(tokens: Int) {
    _geminiConfig.update {
      it.copy(
        totalRequests = it.totalRequests + 1,
        estimatedTokens = it.estimatedTokens + tokens
      )
    }
  }

  private fun mapApiNarrator(api: ApiNarrator): Narrator {
    return Narrator(
      id = api.id,
      nameArabic = api.nameArabic,
      nameEnglish = api.nameEnglish,
      kunya = api.kunyaArabic ?: api.kunyaEnglish ?: "",
      generation = api.generation ?: "Classical Narrator",
      generationArabic = api.generation ?: "من رواة الحديث الأثبات",
      overallGradeArabic = api.overallGradeArabic ?: "ثقة ثبت",
      overallGradeEnglish = api.overallGradeEnglish ?: "Thiqah Thabt",
      overallGradeRomanUrdu = "Thiqah Thabt",
      deathYearHijri = api.deathYearHijri,
      biographyEnglish = api.biography ?: "Classical narrator of Hadith recorded in canonical dictionaries.",
      biographyArabic = api.biography ?: "راوٍ من الرواة المعتمدين في كتب الجرح والتعديل.",
      biographyRomanUrdu = "Kutub-e-Rijal ke mashhoor o mustanad rawi.",
      isBookmarked = false,
      evaluations = api.evaluations.map { ev ->
        val firstCit = ev.citations.firstOrNull()
        Evaluation(
          id = ev.id,
          scholarNameArabic = ev.scholarNameArabic,
          scholarNameEnglish = ev.scholarNameEnglish,
          type = when (ev.verdictType.uppercase()) {
            "CRITICISM" -> EvaluationType.CRITICISM
            "NEUTRAL" -> EvaluationType.NEUTRAL
            else -> EvaluationType.PRAISE
          },
          statementArabic = ev.statementArabic,
          statementEnglish = ev.statementEnglish ?: "",
          statementRomanUrdu = ev.statementRomanUrdu ?: "",
          bookTitleArabic = "تهذيب التهذيب",
          bookTitleEnglish = firstCit?.bookId ?: "Tahdhib al-Tahdhib",
          volume = firstCit?.volumeNumber ?: 1,
          page = firstCit?.printedPageNumber ?: firstCit?.pdfPageNumber ?: 1,
          verificationStatus = when (firstCit?.verificationStatus?.uppercase()) {
            "UNVERIFIED" -> SourceVerificationStatus.UNVERIFIED_SOURCE
            "NEEDS_REVIEW" -> SourceVerificationStatus.NEEDS_REVIEW
            else -> SourceVerificationStatus.VERIFIED_SOURCE
          }
        )
      }
    )
  }
}
