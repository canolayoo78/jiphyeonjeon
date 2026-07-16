package com.ssafy.db.repository;

import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import com.ssafy.db.entity.UserConference;

@Repository
public interface UserConferenceRepository extends JpaRepository<UserConference, Long> {
    List<UserConference> findByConferenceId(Long conferenceId);
    List<UserConference> findByUserId(Long userId);
    void deleteByUserId(Long userId);
    void deleteByConferenceId(Long conferenceId);
}
