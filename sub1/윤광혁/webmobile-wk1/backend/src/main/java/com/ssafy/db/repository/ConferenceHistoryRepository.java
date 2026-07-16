/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.data.jpa.repository.JpaRepository
 *  org.springframework.stereotype.Repository
 */
package com.ssafy.db.repository;

import com.ssafy.db.entity.ConferenceHistory;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface ConferenceHistoryRepository
extends JpaRepository<ConferenceHistory, Long> {
    public List<ConferenceHistory> findByUserIdOrderByInsertedTimeDesc(Long var1);

    public void deleteByUserId(Long var1);

    public void deleteByConferenceId(Long var1);
}

