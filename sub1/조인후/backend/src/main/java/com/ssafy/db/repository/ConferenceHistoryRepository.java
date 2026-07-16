package com.ssafy.db.repository;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import com.ssafy.db.entity.ConferenceHistory;

@Repository
public interface ConferenceHistoryRepository extends JpaRepository<ConferenceHistory, Long> {
    List<ConferenceHistory> findByUserIdOrderByInsertedTimeDesc(Long userId);
    void deleteByUserId(Long userId);
    void deleteByConferenceId(Long conferenceId);
}
