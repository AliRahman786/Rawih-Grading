package com.example.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.Gavel
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Rule
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.model.Language
import com.example.model.MethodologyTier
import com.example.ui.theme.CriticismCrimson
import com.example.ui.theme.ElegantGold
import com.example.ui.theme.VerifiedEmerald

@Composable
fun MethodologyScreen(
  tiers: List<MethodologyTier>,
  language: Language
) {
  LazyColumn(
    modifier = Modifier
      .fillMaxSize()
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(16.dp)
  ) {
    item {
      Card(
        modifier = Modifier
          .fillMaxWidth()
          .testTag("methodology_hero_card"),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
        shape = RoundedCornerShape(14.dp)
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
          ) {
            Icon(Icons.Default.Balance, contentDescription = null, tint = ElegantGold, modifier = Modifier.size(26.dp))
            Text(
              text = if (language == Language.ARABIC) "قواعد الجرح والتعديل ومراتب الرواة" else "Jarh wa Ta'dil Methodology & Grading Scale",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
              color = ElegantGold
            )
          }

          Text(
            text = when (language) {
              Language.ARABIC -> "يعتمد تصنيف الرواة في المنصة على المراتب المعتمدة عند أئمة النقد (كابن أبي حاتم والذهبي وابن حجر)، مع الربط المباشر بالكتب المرفوعة دون اختراع أو تأويل."
              Language.ROMAN_URDU -> "RawihGrading me aimma-e-hadith ke mutayyan karda maratib-e-jarh o ta'deel ki roshni me rijal ki darjabandi ki gayi hai, aur har hukm mustanad kitab ke hawale se marboot hai."
              Language.ENGLISH -> "Transmitters are evaluated according to the classical tiered framework codified by Ibn Abi Hatim, Al-Dhahabi, and Ibn Hajar al-Asqalani. Every verdict is strictly derived from authentic uploaded reference texts."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }
    }

    item {
      Text(
        text = if (language == Language.ARABIC) "المراتب الست المعتمدة لنقد الرواة" else "Canonical Ranks of Hadith Narrators",
        style = MaterialTheme.typography.titleMedium,
        fontWeight = FontWeight.Bold,
        color = MaterialTheme.colorScheme.onSurface
      )
    }

    items(tiers, key = { it.rank }) { tier ->
      MethodologyTierCard(tier = tier, language = language)
    }

    item {
      Spacer(modifier = Modifier.height(32.dp))
    }
  }
}

@Composable
fun MethodologyTierCard(
  tier: MethodologyTier,
  language: Language
) {
  val isTopTier = tier.rank in 1..2
  val isWeakTier = tier.rank in 5..6
  val accentColor = when {
    isTopTier -> VerifiedEmerald
    isWeakTier -> CriticismCrimson
    else -> ElegantGold
  }

  Card(
    modifier = Modifier
      .fillMaxWidth()
      .testTag("tier_card_${tier.rank}"),
    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    shape = RoundedCornerShape(12.dp),
    border = CardDefaults.outlinedCardBorder()
  ) {
    Column(
      modifier = Modifier
        .fillMaxWidth()
        .padding(16.dp),
      verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
      ) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
          Box(
            modifier = Modifier
              .size(28.dp)
              .clip(RoundedCornerShape(6.dp))
              .background(accentColor.copy(alpha = 0.15f))
              .border(1.dp, accentColor, RoundedCornerShape(6.dp)),
            contentAlignment = Alignment.Center
          ) {
            Text(
              text = "${tier.rank}",
              fontWeight = FontWeight.Bold,
              color = accentColor,
              style = MaterialTheme.typography.labelMedium
            )
          }

          Text(
            text = when (language) {
              Language.ARABIC -> tier.termArabic
              Language.ROMAN_URDU -> tier.termRomanUrdu
              Language.ENGLISH -> tier.termEnglish
            },
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Legal & Hadith Status Ruling
      Box(
        modifier = Modifier
          .fillMaxWidth()
          .clip(RoundedCornerShape(8.dp))
          .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f))
          .padding(12.dp)
      ) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text(
            text = if (language == Language.ARABIC) "الحكم الحديثي:" else "Status in Hadith Acceptance:",
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.Bold,
            color = accentColor
          )
          Text(
            text = when (language) {
              Language.ARABIC -> tier.rulingArabic
              Language.ROMAN_URDU -> tier.rulingRomanUrdu
              Language.ENGLISH -> tier.rulingEnglish
            },
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface
          )
        }
      }

      // Archetypal Scholars
      Text(
        text = if (language == Language.ARABIC) "أمثلة: ${tier.exampleScholars}" else "Exemplars: ${tier.exampleScholars}",
        style = MaterialTheme.typography.labelSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant
      )
    }
  }
}
