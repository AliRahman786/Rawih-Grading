package com.example

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ExampleRobolectricTest {

  private fun resolveProjectFile(relativePath: String): File {
    val candidates = listOf(
      File(relativePath),
      File("app/$relativePath"),
      File("../app/$relativePath")
    )
    return candidates.firstOrNull { it.exists() }
      ?: error("Unable to locate $relativePath from working directory ${File(".").absolutePath}")
  }

  @Test
  fun `read string from strings xml resource`() {
    val stringsFile = resolveProjectFile("src/main/res/values/strings.xml")
    val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(stringsFile)
    val stringNodes = doc.getElementsByTagName("string")
    var appName: String? = null
    for (i in 0 until stringNodes.length) {
      val node = stringNodes.item(i)
      val nameAttr = node.attributes?.getNamedItem("name")?.nodeValue
      if (nameAttr == "app_name") {
        appName = node.textContent
        break
      }
    }
    assertEquals("RawihGrading", appName)
  }

  @Test
  fun `manifest declares INTERNET and ACCESS_NETWORK_STATE permissions`() {
    val manifestFile = resolveProjectFile("src/main/AndroidManifest.xml")
    val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(manifestFile)
    val permissionNodes = doc.getElementsByTagName("uses-permission")
    val permissions = mutableSetOf<String>()
    for (i in 0 until permissionNodes.length) {
      val node = permissionNodes.item(i)
      val nameAttr = node.attributes?.getNamedItem("android:name")?.nodeValue
      if (!nameAttr.isNullOrBlank()) {
        permissions.add(nameAttr)
      }
    }
    assertTrue(
      "AndroidManifest.xml must declare android.permission.INTERNET",
      permissions.contains("android.permission.INTERNET")
    )
    assertTrue(
      "AndroidManifest.xml must declare android.permission.ACCESS_NETWORK_STATE",
      permissions.contains("android.permission.ACCESS_NETWORK_STATE")
    )
  }
}
