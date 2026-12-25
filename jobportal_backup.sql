-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: jobportal
-- ------------------------------------------------------
-- Server version	8.0.46

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Current Database: `jobportal`
--

CREATE DATABASE /*!32312 IF NOT EXISTS*/ `jobportal` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;

USE `jobportal`;

--
-- Table structure for table `applications`
--

DROP TABLE IF EXISTS `applications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `applications` (
  `application_id` int NOT NULL AUTO_INCREMENT,
  `job_id` int NOT NULL,
  `user_id` int NOT NULL,
  `applied_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `status` varchar(30) DEFAULT 'Pending',
  PRIMARY KEY (`application_id`),
  UNIQUE KEY `job_id` (`job_id`,`user_id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `applications_ibfk_1` FOREIGN KEY (`job_id`) REFERENCES `jobs` (`job_id`),
  CONSTRAINT `applications_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=22 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `applications`
--

LOCK TABLES `applications` WRITE;
/*!40000 ALTER TABLE `applications` DISABLE KEYS */;
INSERT INTO `applications` VALUES (1,2,1,'2026-12-09 06:19:32','Accepted'),(5,2,19,'2026-12-16 07:11:41','Accepted'),(7,4,1,'2026-12-18 06:44:18','Shortlisted'),(8,3,1,'2026-12-18 06:44:23','Shortlisted');
/*!40000 ALTER TABLE `applications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `assignment_submissions`
--

DROP TABLE IF EXISTS `assignment_submissions`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `assignment_submissions` (
  `submission_id` int NOT NULL AUTO_INCREMENT,
  `assignment_id` int NOT NULL,
  `user_id` int NOT NULL,
  `answer` text,
  `submitted_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `status` enum('Submitted','Evaluated') DEFAULT 'Submitted',
  `marks` int DEFAULT NULL,
  `feedback` text,
  PRIMARY KEY (`submission_id`),
  UNIQUE KEY `assignment_id` (`assignment_id`,`user_id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `assignment_submissions_ibfk_1` FOREIGN KEY (`assignment_id`) REFERENCES `assignments` (`assignment_id`),
  CONSTRAINT `assignment_submissions_ibfk_2` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `assignment_submissions`
--

LOCK TABLES `assignment_submissions` WRITE;
/*!40000 ALTER TABLE `assignment_submissions` DISABLE KEYS */;
INSERT INTO `assignment_submissions` VALUES (1,1,1,'1. Introduction:\r\n\r\nThis assignment demonstrates my understanding of Python programming and problem-solving skills.\r\n\r\n2. Solution:\r\n\r\nI used Python to develop the solution. I divided the problem into smaller steps and implemented the required logic using appropriate programming concepts.\r\n\r\n3. Result:\r\n\r\nThe program executed successfully and produced the expected output.\r\n\r\n4. Conclusion:\r\n\r\nThrough this assignment, I improved my programming knowledge, logical thinking, and practical problem-solving skills.','2026-12-16 15:29:46','Evaluated',85,'good improvement');
/*!40000 ALTER TABLE `assignment_submissions` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `assignments`
--

DROP TABLE IF EXISTS `assignments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `assignments` (
  `assignment_id` int NOT NULL AUTO_INCREMENT,
  `employer_id` int NOT NULL,
  `title` varchar(150) NOT NULL,
  `description` text NOT NULL,
  `due_date` date DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`assignment_id`),
  KEY `employer_id` (`employer_id`),
  CONSTRAINT `assignments_ibfk_1` FOREIGN KEY (`employer_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `assignments`
--

LOCK TABLES `assignments` WRITE;
/*!40000 ALTER TABLE `assignments` DISABLE KEYS */;
INSERT INTO `assignments` VALUES (1,7,'Python Student Management System','Develop a Student Management System using Python.\r\n\r\nRequirements:\r\n1. Add student details (Name, Roll Number, Department).\r\n2. Display all student details.\r\n3. Search for a student using Roll Number.\r\n4. Update student information.\r\n5. Delete student records.\r\n\r\nUse Python concepts such as functions, lists, and dictionaries.\r\n\r\nSubmit your source code and explain how your project works.','2026-12-28','2026-12-16 14:17:45');
/*!40000 ALTER TABLE `assignments` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `employer_profiles`
--

DROP TABLE IF EXISTS `employer_profiles`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `employer_profiles` (
  `employer_id` int NOT NULL,
  `company_name` varchar(150) DEFAULT NULL,
  `industry` varchar(100) DEFAULT NULL,
  `website` varchar(255) DEFAULT NULL,
  `company_size` varchar(50) DEFAULT NULL,
  `founded_year` int DEFAULT NULL,
  `company_location` varchar(150) DEFAULT NULL,
  `company_description` text,
  `contact_person` varchar(100) DEFAULT NULL,
  `company_email` varchar(150) DEFAULT NULL,
  `company_phone` varchar(20) DEFAULT NULL,
  `company_logo` varchar(255) DEFAULT NULL,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`employer_id`),
  CONSTRAINT `employer_profiles_ibfk_1` FOREIGN KEY (`employer_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `employer_profiles`
--

LOCK TABLES `employer_profiles` WRITE;
/*!40000 ALTER TABLE `employer_profiles` DISABLE KEYS */;
INSERT INTO `employer_profiles` VALUES (7,'ABC Technologies Pvt. Ltd.','Information Technology','https://www.abctech.com/','1-10 Employees',2015,'chennai','ABC Technologies is a software development company specializing in web applications, AI solutions and cloud services.','Nandhini','720724110093@hicet.ac.in','9363747081','company_7_IMG_E4474.JPG','2026-12-21 08:38:22');
/*!40000 ALTER TABLE `employer_profiles` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `interviews`
--

DROP TABLE IF EXISTS `interviews`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `interviews` (
  `interview_id` int NOT NULL AUTO_INCREMENT,
  `application_id` int NOT NULL,
  `employer_id` int NOT NULL,
  `candidate_id` int NOT NULL,
  `interview_date` datetime NOT NULL,
  `interview_mode` enum('Online','Phone','In-person') NOT NULL,
  `meeting_link` varchar(500) DEFAULT NULL,
  `interview_location` varchar(255) DEFAULT NULL,
  `notes` text,
  `status` enum('Scheduled','Cancelled','Completed') DEFAULT 'Scheduled',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`interview_id`),
  KEY `idx_interview_employer` (`employer_id`),
  KEY `idx_interview_candidate` (`candidate_id`),
  KEY `idx_interview_application` (`application_id`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `interviews`
--

LOCK TABLES `interviews` WRITE;
/*!40000 ALTER TABLE `interviews` DISABLE KEYS */;
INSERT INTO `interviews` VALUES (1,1,7,1,'2026-12-28 00:00:00','Online','https://classroom.google.com/?utm_source=chatgpt.com',NULL,'on time','Scheduled','2026-12-20 15:39:25'),(2,5,7,19,'2027-02-07 11:00:00','Online','https://classroom.google.com/?utm_source=chatgpt.com','chennai','on time','Scheduled','2026-12-21 10:37:33');
/*!40000 ALTER TABLE `interviews` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `jobs`
--

DROP TABLE IF EXISTS `jobs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `jobs` (
  `job_id` int NOT NULL AUTO_INCREMENT,
  `employer_id` int NOT NULL,
  `job_title` varchar(100) NOT NULL,
  `company_name` varchar(100) NOT NULL,
  `location` varchar(100) DEFAULT NULL,
  `salary` varchar(50) DEFAULT NULL,
  `job_description` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`job_id`),
  KEY `employer_id` (`employer_id`),
  CONSTRAINT `jobs_ibfk_1` FOREIGN KEY (`employer_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `jobs`
--

LOCK TABLES `jobs` WRITE;
/*!40000 ALTER TABLE `jobs` DISABLE KEYS */;
INSERT INTO `jobs` VALUES (2,7,'manager','wipro','bangalore','25000','i have one year  manager experiences in amazon \r\n','2026-12-07 16:01:01'),(3,7,'Python Developer','TCS','chennai','25000','3 year experiences','2026-12-18 06:41:38'),(4,7,'web developer','amazon','chennai','30000','frachers needed','2026-12-18 06:43:43');
/*!40000 ALTER TABLE `jobs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `notifications`
--

DROP TABLE IF EXISTS `notifications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `notifications` (
  `notification_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `message` text NOT NULL,
  `is_read` tinyint(1) DEFAULT '0',
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`notification_id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `notifications_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `notifications`
--

LOCK TABLES `notifications` WRITE;
/*!40000 ALTER TABLE `notifications` DISABLE KEYS */;
INSERT INTO `notifications` VALUES (1,19,'Your application for manager has been Accepted.',0,'2026-12-16 16:02:44'),(2,19,'Your application for manager has been Accepted.',0,'2026-12-16 16:02:46'),(3,1,'Your application for manager has been Accepted.',0,'2026-12-16 16:02:50'),(4,1,'Your assignment Python Student Management System has been evaluated. Marks: 85/100. Feedback: good improvement',0,'2026-12-16 16:11:59'),(5,1,'Congratulations! You have been shortlisted for web developer.',0,'2026-12-20 14:53:32'),(6,1,'Congratulations! You have been shortlisted for Python Developer.',0,'2026-12-20 14:53:43'),(7,1,'An interview has been scheduled for manager on 2026-12-28. Mode: Online.',0,'2026-12-20 15:39:25'),(8,1,'Your assignment Python Student Management System has been evaluated. Marks: 85/100. Feedback: good improvement',0,'2026-12-20 16:22:24'),(9,19,'An interview has been scheduled for manager on 2027-02-07T11:00. Mode: Online.',0,'2026-12-21 10:37:33');
/*!40000 ALTER TABLE `notifications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `resumes`
--

DROP TABLE IF EXISTS `resumes`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `resumes` (
  `resume_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `file_name` varchar(255) NOT NULL,
  `uploaded_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`resume_id`),
  UNIQUE KEY `user_id` (`user_id`),
  CONSTRAINT `resumes_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `resumes`
--

LOCK TABLES `resumes` WRITE;
/*!40000 ALTER TABLE `resumes` DISABLE KEYS */;
/*!40000 ALTER TABLE `resumes` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `talent_pool`
--

DROP TABLE IF EXISTS `talent_pool`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `talent_pool` (
  `saved_candidate_id` int NOT NULL AUTO_INCREMENT,
  `employer_id` int NOT NULL,
  `candidate_id` int NOT NULL,
  `notes` text,
  `saved_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`saved_candidate_id`),
  UNIQUE KEY `unique_saved_candidate` (`employer_id`,`candidate_id`)
) ENGINE=InnoDB AUTO_INCREMENT=9 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `talent_pool`
--

LOCK TABLES `talent_pool` WRITE;
/*!40000 ALTER TABLE `talent_pool` DISABLE KEYS */;
INSERT INTO `talent_pool` VALUES (1,7,1,'','2026-12-21 05:11:44'),(3,7,19,'','2026-12-20 15:04:15');
/*!40000 ALTER TABLE `talent_pool` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `full_name` varchar(100) NOT NULL,
  `email` varchar(100) NOT NULL,
  `phone` varchar(15) DEFAULT NULL,
  `password_hash` varchar(255) NOT NULL,
  `user_type` enum('job_seeker','employer') NOT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `resume_filename` varchar(255) DEFAULT NULL,
  `skills` text,
  `profile_photo` varchar(255) DEFAULT NULL,
  `job_title` varchar(150) DEFAULT NULL,
  `professional_summary` text,
  `location` varchar(150) DEFAULT NULL,
  `experience_years` varchar(50) DEFAULT NULL,
  `preferred_location` varchar(150) DEFAULT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB AUTO_INCREMENT=24 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--

LOCK TABLES `users` WRITE;
/*!40000 ALTER TABLE `users` DISABLE KEYS */;
INSERT INTO `users` VALUES (1,'Nandhini K','nandhini6907@gmail.com','9363747081','scrypt:32768:8:1$JN09lZ1pZHOEGI4r$42d1767bfbcb03c302ab22340e6af85fc66ffbc220f66704f7d189a60a111987a152c3a6374464c38b802d808fcb3b5ed994c0ea80f6041e560764261b3a9430','job_seeker','2026-12-01 16:00:22','user_1_Deepadharshini_resume.pdf','HTML','user_1_IMG_E4429.JPG','','Motivated and enthusiastic Information Technology student with a strong foundation in Python, Java, C, JavaScript, HTML and web development. Passionate about Artificial Intelligence, Machine Learning and building innovative technology solutions. Experienced in developing academic projects, including web-based applications, with an interest in problem-solving and continuous learning. Eager to apply technical knowledge, enhance practical skills and contribute to real-world projects while growing as a software developer.','salem','frachers','chennai'),(4,'Nandhini K','720724110073@hicet.ac.in','9363747081','scrypt:32768:8:1$l7LAJPKj5WoZlIgR$599572be88aeeac1176ee2b499e8b3cce157e7891a0bf767c1f8096fec3a18f131188fe1e1e54fedf276a474e58501ec2c70878f485ff7b8864e199868a7cc49','job_seeker','2026-12-02 09:25:09',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(7,'Nandhini','720724110093@hicet.ac.in','9363747081','scrypt:32768:8:1$pxklMXSHtWy09EHF$ca8917e49341d107efb7f7632e09fe15579422ca17824ae35bc0fb60a24d0942eba64d0ea50f28f0fa30ce5750aa6fc4fb1a3053d696583eff277e81b1a9c224','employer','2026-12-07 15:41:50',NULL,'','user_7_IMG_E4040.JPG','','','','',''),(11,'deepa ','720724110105@hicet.ac.in','9363747081','scrypt:32768:8:1$T1VRVOK9I3X4Fetn$89e75f7a8537b43c2c0507fcf2c72de0fd55558d680b10d51ab9cd20221a6545e177508488292377e14c49bdfb671b8da25cd3c8949be7e4211f1b42df8c859f','employer','2026-12-14 10:01:25',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(13,'surya','720724110115@hicet.ac.in','9363747081','scrypt:32768:8:1$vDdjD7BFowdIAxyh$bda17e8ce83dd0da9370ceb444ae456eafe94743229c3266a0f775218c3d006818b6fd99691e926e46b5b509fcf19cd741a8ba6573eaf35d5690ffa56af9ffca','employer','2026-12-15 04:12:56',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(19,'Rahul Kumar','rahul123@gmail.com','8870936380','scrypt:32768:8:1$yCfqOoZQXBIeHNBu$1359eae5e92bbe5ff545fbb1414945e4caa1280904da0ca343e217cc23e7dc8d077ea8643ff6f3533066e2682d396d2cb835ec7b8fa379a8eed8ffb4d4242a34','job_seeker','2026-12-16 07:09:02',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL),(23,'kavitha kasi','kavithakasi@123','6381304413','scrypt:32768:8:1$VcLUkpJrYDhr70jy$6f8c1151fa5fff1249a3ce0205148a36186818c2240b24362ef24667abf8c612b11b0b30f0d2ab3c2fc7d2519c75b0438c0388167d7ed6b90db18df48b08992c','job_seeker','2026-12-17 16:57:52',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-21 23:12:05
