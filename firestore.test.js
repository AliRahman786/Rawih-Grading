const {
  initializeTestEnvironment,
  assertFails,
  assertSucceeds,
} = require("@firebase/rules-unit-testing");
const { test, before, after, beforeEach } = require("node:test");
const fs = require("node:fs");

let testEnv;
const PROJECT_ID = process.env.GCP_PROJECT || "demo-no-project";
const ALICE_UID = "alice_123";
const BOB_UID = "bob_456";

const [emulatorHost, emulatorPortStr] = (process.env.FIRESTORE_EMULATOR_HOST || "127.0.0.1:8085").split(":");
const emulatorPort = parseInt(emulatorPortStr, 10);

before(async () => {
  const rules = fs.readFileSync("./firestore.rules", "utf8");
  testEnv = await initializeTestEnvironment({
    projectId: PROJECT_ID,
    firestore: {
      rules,
      host: emulatorHost,
      port: emulatorPort,
    },
  });
});

after(async () => {
  if (testEnv) {
    await testEnv.cleanup();
  }
});

beforeEach(async () => {
  if (testEnv) {
    await testEnv.clearFirestore();
  }
});

test("Unauthenticated user cannot read or write /users/{userId}", async () => {
  const unauthDb = testEnv.unauthenticatedContext().firestore();
  await assertFails(unauthDb.collection("users").doc(ALICE_UID).get());
});

test("Authenticated user can create and read their own UserSyncProfile", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const now = new Date();
  await assertSucceeds(
    aliceDb.collection("users").doc(ALICE_UID).set({
      userId: ALICE_UID,
      displayName: "Dr. Ahmad",
      email: "ahmad@rawihgrading.org",
      preferredLanguage: "ar",
      bookmarkedNarratorIds: ["n_zuhri"],
      createdAt: now,
      updatedAt: now,
    })
  );
  await assertSucceeds(aliceDb.collection("users").doc(ALICE_UID).get());
});

test("Authenticated user cannot read or overwrite another user's profile", async () => {
  const now = new Date();
  await testEnv.withSecurityRulesDisabled(async (ctx) => {
    await ctx.firestore().collection("users").doc(BOB_UID).set({
      userId: BOB_UID,
      displayName: "Bob Researcher",
      preferredLanguage: "en",
      createdAt: now,
      updatedAt: now,
    });
  });

  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  await assertFails(aliceDb.collection("users").doc(BOB_UID).get());
  await assertFails(
    aliceDb.collection("users").doc(BOB_UID).set({
      userId: BOB_UID,
      displayName: "Spoofed",
      preferredLanguage: "en",
      createdAt: now,
      updatedAt: now,
    })
  );
});

test("Shadow update with unauthorized extra field is rejected", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const now = new Date(Date.now() - 1000);
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).set({
      userId: ALICE_UID,
      displayName: "Dr. Ahmad",
      preferredLanguage: "en",
      isAdmin: true,
      createdAt: now,
      updatedAt: now,
    })
  );
});

test("Authenticated user can save, list, and delete their own Favorite narrator", async () => {
  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  const now = new Date(Date.now() - 1000);
  const favRef = aliceDb.collection("users").doc(ALICE_UID).collection("favorites").doc("narrator_malik");

  await assertSucceeds(
    favRef.set({
      userId: ALICE_UID,
      narratorId: "narrator_malik",
      nameArabic: "مالك بن أنس",
      canonicalName: "Imam Malik ibn Anas",
      kunya: "أبو عبد الله",
      generation: "Tabi' al-Tabi'in",
      overallGradeArabic: "ثقة ثبت حجة",
      overallGradeEnglish: "Thiqah Thabt Hujjah",
      deathYearHijri: 179,
      savedAt: now,
      updatedAt: now,
    })
  );

  await assertSucceeds(favRef.get());
  await assertSucceeds(aliceDb.collection("users").doc(ALICE_UID).collection("favorites").get());
  await assertSucceeds(favRef.delete());
});

test("Unauthenticated and cross-user access to /users/{uid}/favorites is denied", async () => {
  const now = new Date(Date.now() - 1000);
  await testEnv.withSecurityRulesDisabled(async (ctx) => {
    await ctx.firestore()
      .collection("users").doc(BOB_UID)
      .collection("favorites").doc("narrator_malik")
      .set({
        userId: BOB_UID,
        narratorId: "narrator_malik",
        nameArabic: "مالك بن أنس",
        canonicalName: "Imam Malik",
        savedAt: now,
        updatedAt: now,
      });
  });

  const unauthDb = testEnv.unauthenticatedContext().firestore();
  await assertFails(
    unauthDb.collection("users").doc(BOB_UID).collection("favorites").doc("narrator_malik").get()
  );

  const aliceDb = testEnv.authenticatedContext(ALICE_UID).firestore();
  await assertFails(
    aliceDb.collection("users").doc(BOB_UID).collection("favorites").doc("narrator_malik").get()
  );
  await assertFails(
    aliceDb.collection("users").doc(BOB_UID).collection("favorites").doc("narrator_malik").delete()
  );
  await assertFails(
    aliceDb.collection("users").doc(ALICE_UID).collection("favorites").doc("narrator_malik").set({
      userId: ALICE_UID,
      narratorId: "narrator_malik",
      nameArabic: "مالك بن أنس",
      canonicalName: "Imam Malik",
      savedAt: new Date(Date.now() + 60000),
      updatedAt: now,
    })
  );
});
